"""
Order Services - Business logic extracted from views for testability and reusability.
"""
import random
import string
from datetime import datetime, timedelta
from decimal import Decimal

import razorpay
from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

from apps.cart.models import Cart
from apps.products.models import Product, ProductVariant
from . import pricing
from .models import InvoiceSequence, Order, OrderItem, PaymentVerification
from .utils import send_order_confirmation_email


class OrderService:
    """Service layer for order operations."""

    # Statuses a customer may still cancel. Once shipped the goods are with
    # the courier, so cancellation has to go through support instead.
    CANCELLABLE_STATUSES = ('pending', 'confirmed', 'packed')

    # Payment methods that are settled by the gateway (Razorpay) rather than
    # by a manual UTR reference the customer types in.
    GATEWAY_PAYMENT_METHODS = ('upi', 'card', 'netbanking')

    @staticmethod
    def generate_order_number() -> str:
        """Generate a unique order number."""
        return 'ORD' + ''.join(random.choices(string.digits, k=8))

    @staticmethod
    def generate_tracking_number() -> str:
        """Generate a tracking number."""
        return 'TRK' + ''.join(random.choices(string.digits, k=10))

    @classmethod
    def _unique_order_number(cls) -> str:
        """Generate an order number that is not already taken.

        The random 8-digit space is large but not collision-free; retrying
        avoids a 500 from the unique constraint.
        """
        for _ in range(10):
            candidate = cls.generate_order_number()
            if not Order.objects.filter(order_number=candidate).exists():
                return candidate
        return 'ORD' + timezone.now().strftime('%Y%m%d%H%M%S%f')

    @staticmethod
    def _financial_year(now=None) -> str:
        now = now or timezone.now()
        start = now.year if now.month >= 4 else now.year - 1
        return f"{start}-{str(start + 1)[-2:]}"

    @classmethod
    def _next_invoice_number(cls) -> str:
        """Allocate the next consecutive invoice number for this financial year.

        Must be called inside a transaction; the row lock serialises concurrent
        checkouts so two orders never share a number.
        """
        fy = cls._financial_year()
        sequence, _ = InvoiceSequence.objects.select_for_update().get_or_create(
            financial_year=fy
        )
        sequence.last_number += 1
        sequence.save(update_fields=['last_number'])
        return f"AM/{fy}/{sequence.last_number:05d}"

    @classmethod
    def create_order(cls, user, items_data, order_data, allow_backorder=False, idempotency_key=None):
        """
        Create a new order with atomic transaction.

        Args:
            user: The user placing the order
            items_data: List of dicts with product_id, quantity, variant
            order_data: Dict with delivery_address, delivery_option,
                       scheduled_date, payment_method, transaction_id and
                       optionally buyer_state / buyer_gstin / buyer_business_name.
                       Prices are always computed server-side.
            allow_backorder: Whether to allow orders with insufficient stock
            idempotency_key: Optional client-generated key to prevent duplicate orders

        Returns:
            Order instance

        Raises:
            ValueError: If validation fails
            Product.DoesNotExist: If product not found
        """
        if not items_data:
            raise ValueError('No items provided')

        # Idempotency check: return existing order if key already used
        if idempotency_key:
            existing = Order.objects.filter(
                user=user, idempotency_key=idempotency_key
            ).first()
            if existing:
                return existing

        product_ids = [item['product_id'] for item in items_data]
        variant_ids = [item['variant_id'] for item in items_data if item.get('variant_id')]

        with transaction.atomic():
            # Lock product rows for stock validation. Inactive products are
            # excluded here as well as in the cart: a draft must never be
            # purchasable even if a stale cart or a direct API call references it.
            products = {
                p.id: p for p in Product.objects.select_for_update().filter(
                    id__in=product_ids, is_active=True
                )
            }
            # Lock variant rows (when supplied) for variant-level stock validation
            variants = {
                v.id: v for v in ProductVariant.objects.select_for_update().filter(id__in=variant_ids)
            }

            # Validate all products exist and are published
            inactive_ids = []
            for item_data in items_data:
                pid = item_data['product_id']
                if pid not in products:
                    if Product.objects.filter(id=pid).exists():
                        inactive_ids.append(pid)
                    else:
                        raise Product.DoesNotExist(f'Product with id {pid} not found')
            if inactive_ids:
                raise ValueError(
                    'These products are not available for purchase: '
                    + ', '.join(str(pid) for pid in inactive_ids)
                )

            # A price-on-request product has no public price, so it cannot be
            # ordered directly. The buyer must ask for a quote first.
            price_on_request_ids = [
                pid for pid, product in products.items() if product.price_on_request
            ]
            if price_on_request_ids:
                raise ValueError(
                    'These products are price on request. Please contact us for a quote: '
                    + ', '.join(str(pid) for pid in price_on_request_ids)
                )

            # Resolve the exact variant for each line (explicit id, else label match)
            resolved_variants = {}
            for item_data in items_data:
                product = products[item_data['product_id']]
                variant_obj = None
                vid = item_data.get('variant_id')
                if vid and vid in variants:
                    variant_obj = variants[vid]
                elif item_data.get('variant'):
                    label = item_data['variant']
                    name = label.split(':', 1)[1].strip() if ':' in label else label.strip()
                    variant_obj = product.variants.filter(name__iexact=name, is_active=True).first()
                resolved_variants[item_data['product_id']] = variant_obj

            # Validate stock (variant stock when a variant is selected, else product stock)
            #
            # A line that exceeds stock is NOT rejected: the order is placed as
            # a made-to-order (backorder) and delivered in 7 days. We only record
            # whether any line was short so the order can be flagged.
            backorder_lines = []
            for item_data in items_data:
                product = products[item_data['product_id']]
                qty = item_data['quantity']
                variant_obj = resolved_variants.get(item_data['product_id'])
                if variant_obj:
                    if variant_obj.stock < qty:
                        backorder_lines.append(item_data['product_id'])
                elif product.stock < qty:
                    backorder_lines.append(item_data['product_id'])
            is_backorder = bool(backorder_lines)

            # --- Server-side pricing -------------------------------------
            # Never trust subtotal / discount / tax / total from the client.
            lines = []
            for item_data in items_data:
                product = products[item_data['product_id']]
                variant_obj = resolved_variants.get(item_data['product_id'])
                unit_price = variant_obj.effective_base_price if variant_obj else product.base_price
                lines.append({
                    'unit_price': unit_price,
                    'quantity': item_data['quantity'],
                    'tax_rate': product.tax_rate,
                })

            buyer_state = order_data.get('buyer_state') or ''
            totals = pricing.compute_totals(
                lines,
                delivery_option=order_data.get('delivery_option'),
                buyer_state=buyer_state,
            )

            payment_method = order_data.get('payment_method') or 'advance'
            payment_status, transaction_id = cls._resolve_payment(
                user=user,
                payment_method=payment_method,
                transaction_id=order_data.get('transaction_id'),
            )

            order = Order.objects.create(
                user=user,
                order_number=cls._unique_order_number(),
                invoice_number=cls._next_invoice_number(),
                tracking_number=cls.generate_tracking_number(),
                courier_partner='BlueDart Express',
                idempotency_key=idempotency_key,
                subtotal=totals['subtotal'],
                discount=totals['discount'],
                cgst=totals['cgst'],
                sgst=totals['sgst'],
                igst=totals['igst'],
                delivery_charges=totals['delivery_charges'],
                total=totals['total'],
                delivery_address=order_data.get('delivery_address') or '',
                delivery_option=totals['delivery_option'],
                scheduled_date=cls._delivery_date(order_data.get('scheduled_date'), is_backorder),
                is_backorder=is_backorder,
                payment_method=payment_method,
                payment_status=payment_status,
                transaction_id=transaction_id,
                buyer_gstin=order_data.get('buyer_gstin') or '',
                buyer_business_name=order_data.get('buyer_business_name') or '',
                place_of_supply=totals['place_of_supply'],
            )

            # Create order items and decrement stock
            for item_data in items_data:
                product = products[item_data['product_id']]
                qty = item_data['quantity']
                variant_obj = resolved_variants.get(item_data['product_id'])

                # Price by variant when selected, otherwise by product.
                unit_price = variant_obj.effective_base_price if variant_obj else product.base_price
                variant_label = item_data.get('variant')
                if variant_obj:
                    variant_label = f"{variant_obj.variant_type}: {variant_obj.name}"

                OrderItem.objects.create(
                    order=order,
                    product=product,
                    quantity=qty,
                    variant=variant_label,
                    variant_ref=variant_obj,
                    price=unit_price,
                    total=unit_price * qty,
                    # --- Immutable snapshots so the invoice never changes later ---
                    sku=(variant_obj.effective_sku if variant_obj else product.sku),
                    product_name=product.name,
                    hsn_code=product.hsn_code,
                    tax_rate=product.tax_rate,
                    unit=product.unit,
                    is_backorder=item_data['product_id'] in backorder_lines,
                )

                # Decrement variant stock when applicable, else product stock.
                # A backorder line has no stock to take, so skip it.
                if item_data['product_id'] in backorder_lines:
                    continue
                if variant_obj:
                    if variant_obj.stock >= qty:
                        ProductVariant.objects.filter(id=variant_obj.id).update(
                            stock=F('stock') - qty
                        )
                        variant_obj.refresh_from_db()
                        cls._update_variant_stock_status(variant_obj)
                elif product.stock >= qty:
                    Product.objects.filter(id=product.id).update(stock=F('stock') - qty)
                    product.refresh_from_db()
                    cls._update_stock_status(product)

            # Clear user's cart
            cls._clear_user_cart(user)

        # Send confirmation email (outside transaction)
        send_order_confirmation_email(order)

        return order

    @staticmethod
    def _delivery_date(requested_date, is_backorder):
        """Delivery date for the order.

        A made-to-order (backorder) order is delivered in 7 days, so its date is
        always set to today + 7 regardless of what the client asked for.
        """
        if is_backorder:
            return timezone.localdate() + timedelta(days=7)
        return requested_date

    @classmethod
    def _resolve_payment(cls, user, payment_method, transaction_id):
        """Decide the payment status from server-verified facts only.

        Gateway payments are only marked Paid when the payment id matches a
        signature the server verified earlier. Manual methods (advance / QR /
        credit terms) stay Pending until an admin confirms the money arrived.
        """
        if payment_method in cls.GATEWAY_PAYMENT_METHODS and transaction_id:
            verification = PaymentVerification.objects.filter(
                user=user,
                razorpay_payment_id=transaction_id,
                consumed_at__isnull=True,
            ).first()
            if verification:
                verification.consumed_at = timezone.now()
                verification.save(update_fields=['consumed_at'])
                return 'Paid', transaction_id
        return 'Pending', transaction_id
    
    @staticmethod
    def _update_variant_stock_status(variant):
        """Update variant stock status based on current stock."""
        if variant.stock == 0:
            variant.stock_status = 'out-of-stock'
        elif variant.stock <= 5:
            variant.stock_status = 'low-stock'
        else:
            variant.stock_status = 'in-stock'
        variant.save(update_fields=['stock_status'])
    
    @staticmethod
    def _update_stock_status(product):
        """Update product stock status based on current stock."""
        if product.stock == 0:
            product.stock_status = 'out-of-stock'
        elif product.stock <= 5:
            product.stock_status = 'low-stock'
        else:
            product.stock_status = 'in-stock'
        product.save(update_fields=['stock_status'])
    
    @staticmethod
    def _clear_user_cart(user):
        """Clear user's cart after successful order."""
        try:
            cart = Cart.objects.get(user=user)
            cart.items.all().delete()
        except Cart.DoesNotExist:
            pass
    
    @classmethod
    def update_order_status(cls, order, new_status):
        """Update order status with timestamp tracking."""
        valid_statuses = {choice[0] for choice in Order.STATUS_CHOICES}
        if new_status not in valid_statuses:
            raise ValueError(f'Invalid order status: {new_status}')

        order.status = new_status
        now = timezone.now()

        if new_status == 'confirmed' and not order.confirmed_at:
            order.confirmed_at = now
        elif new_status == 'packed' and not order.packed_at:
            order.packed_at = now
        elif new_status == 'shipped' and not order.shipped_at:
            order.shipped_at = now
        elif new_status == 'delivered' and not order.delivered_at:
            order.delivered_at = now

        order.save()
        return order

    @classmethod
    def cancel_order(cls, order):
        """Cancel an order and put its stock back.

        Raises ValueError when the order is no longer cancellable.
        """
        if order.status == 'cancelled':
            raise ValueError('This order is already cancelled.')
        if order.status not in cls.CANCELLABLE_STATUSES:
            raise ValueError(
                'This order can no longer be cancelled. Please contact support.'
            )

        with transaction.atomic():
            # Lock the order row so two cancel requests cannot both restore stock.
            locked = Order.objects.select_for_update().get(pk=order.pk)
            if locked.status == 'cancelled':
                raise ValueError('This order is already cancelled.')

            for item in locked.items.select_related('variant_ref', 'product'):
                # A backorder line never took stock, so there is nothing to put
                # back. Restoring it would invent inventory.
                if item.is_backorder:
                    continue
                if item.variant_ref_id:
                    ProductVariant.objects.filter(id=item.variant_ref_id).update(
                        stock=F('stock') + item.quantity
                    )
                    variant = ProductVariant.objects.get(id=item.variant_ref_id)
                    cls._update_variant_stock_status(variant)
                elif item.product_id:
                    Product.objects.filter(id=item.product_id).update(
                        stock=F('stock') + item.quantity
                    )
                    product = Product.objects.get(id=item.product_id)
                    cls._update_stock_status(product)

            locked.status = 'cancelled'
            locked.save(update_fields=['status', 'updated_at'])

        return locked


class PaymentService:
    """Service layer for payment operations."""
    
    @staticmethod
    def _get_razorpay_client():
        """Get configured Razorpay client."""
        if not settings.RAZORPAY_KEY_ID or not settings.RAZORPAY_KEY_SECRET:
            raise ValueError('Payment gateway not configured')
        return razorpay.Client(
            auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET)
        )
    
    @classmethod
    def create_razorpay_order(cls, amount):
        """
        Create a Razorpay order.

        Args:
            amount: Amount in rupees (will be converted to paise)

        Returns:
            Dict with order_id, amount, currency, key_id
        """
        client = cls._get_razorpay_client()

        razorpay_order = client.order.create({
            'amount': int(float(amount) * 100),  # Convert to paise
            'currency': 'INR',
            'payment_capture': 1
        })

        return {
            'order_id': razorpay_order['id'],
            'amount': razorpay_order['amount'],
            'currency': razorpay_order['currency'],
            'key_id': settings.RAZORPAY_KEY_ID
        }

    @classmethod
    def verify_razorpay_payment(cls, razorpay_order_id, razorpay_payment_id, razorpay_signature, user=None):
        """
        Verify Razorpay payment signature and record the verified payment.

        Args:
            razorpay_order_id: Razorpay order ID
            razorpay_payment_id: Razorpay payment ID
            razorpay_signature: Razorpay signature
            user: The authenticated user who made the payment

        Returns:
            Dict with status, message, payment_id

        Raises:
            razorpay.errors.SignatureVerificationError: If signature invalid
        """
        client = cls._get_razorpay_client()

        params_dict = {
            'razorpay_order_id': razorpay_order_id,
            'razorpay_payment_id': razorpay_payment_id,
            'razorpay_signature': razorpay_signature
        }

        client.utility.verify_payment_signature(params_dict)

        # Record the verified payment so create_order can mark the order Paid
        # without trusting the client's payment_status field.
        if user is not None:
            PaymentVerification.objects.get_or_create(
                razorpay_payment_id=razorpay_payment_id,
                defaults={
                    'user': user,
                    'razorpay_order_id': razorpay_order_id,
                },
            )

        return {
            'status': 'success',
            'message': 'Payment verified successfully',
            'payment_id': razorpay_payment_id
        }


class StockService:
    """Service layer for stock validation."""
    
    @staticmethod
    def validate_stock(items):
        """
        Validate stock availability for items.

        A line that exceeds stock is NOT an error: it is placed as a
        made-to-order (backorder) and delivered in 7 days. This check therefore
        only reports products that do not exist.

        Args:
            items: List of dicts with product_id, quantity

        Returns:
            Tuple (is_valid, out_of_stock_list)
        """
        out_of_stock = []

        for item in items:
            try:
                Product.objects.get(id=item['product_id'])
            except Product.DoesNotExist:
                out_of_stock.append({
                    'name': f"Product #{item['product_id']}",
                    'available': 0,
                    'requested': item.get('quantity', 1)
                })

        return len(out_of_stock) == 0, out_of_stock
