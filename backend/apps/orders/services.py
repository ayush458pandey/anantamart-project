"""
Order Services - Business logic extracted from views for testability and reusability.
"""
import random
import string
from datetime import datetime
from decimal import Decimal

import razorpay
from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.cart.models import Cart
from apps.products.models import Product, ProductVariant
from .models import Order, OrderItem
from .utils import send_order_confirmation_email


class OrderService:
    """Service layer for order operations."""
    
    @staticmethod
    def generate_order_number() -> str:
        """Generate a unique order number."""
        return 'ORD' + ''.join(random.choices(string.digits, k=8))
    
    @staticmethod
    def generate_tracking_number() -> str:
        """Generate a tracking number."""
        return 'TRK' + ''.join(random.choices(string.digits, k=10))
    
    @classmethod
    def create_order(cls, user, items_data, order_data, allow_backorder=False, idempotency_key=None):
        """
        Create a new order with atomic transaction.
        
        Args:
            user: The user placing the order
            items_data: List of dicts with product_id, quantity, variant
            order_data: Dict with subtotal, discount, cgst, sgst, delivery_charges, total,
                       delivery_address, delivery_option, scheduled_date, payment_method,
                       payment_status, transaction_id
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
            if not allow_backorder:
                out_of_stock = []
                for item_data in items_data:
                    product = products[item_data['product_id']]
                    qty = item_data['quantity']
                    variant_obj = resolved_variants.get(item_data['product_id'])
                    if variant_obj:
                        if variant_obj.stock < qty:
                            out_of_stock.append(
                                f"{product.name} ({variant_obj.name}) (available: {variant_obj.stock}, requested: {qty})"
                            )
                    elif product.stock < qty:
                        out_of_stock.append(
                            f"{product.name} (available: {product.stock}, requested: {qty})"
                        )
                if out_of_stock:
                    raise ValueError(f'Insufficient stock for: {", ".join(out_of_stock)}')
            
            # Create order
            order = Order.objects.create(
                user=user,
                order_number=cls.generate_order_number(),
                tracking_number=cls.generate_tracking_number(),
                courier_partner='BlueDart Express',
                idempotency_key=idempotency_key,
                **order_data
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
                )
                
                # Decrement variant stock when applicable, else product stock.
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

    # Statuses a customer may still cancel. Once shipped the goods are with
    # the courier, so cancellation has to go through support instead.
    CANCELLABLE_STATUSES = ('pending', 'confirmed', 'packed')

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
                if item.variant_ref_id:
                    ProductVariant.objects.filter(id=item.variant_ref_id).update(
                        stock=F('stock') + item.quantity
                    )
                    variant = ProductVariant.objects.get(id=item.variant_ref_id)
                    cls._update_variant_stock_status(variant)
                else:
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
    def verify_razorpay_payment(cls, razorpay_order_id, razorpay_payment_id, razorpay_signature):
        """
        Verify Razorpay payment signature.
        
        Args:
            razorpay_order_id: Razorpay order ID
            razorpay_payment_id: Razorpay payment ID
            razorpay_signature: Razorpay signature
            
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
        
        Args:
            items: List of dicts with product_id, quantity
            
        Returns:
            Tuple (is_valid, out_of_stock_list)
        """
        out_of_stock = []
        
        for item in items:
            try:
                product = Product.objects.get(id=item['product_id'])
                qty = item.get('quantity', 1)
                if product.stock < qty:
                    out_of_stock.append({
                        'name': product.name,
                        'available': product.stock,
                        'requested': qty
                    })
            except Product.DoesNotExist:
                out_of_stock.append({
                    'name': f"Product #{item['product_id']}",
                    'available': 0,
                    'requested': item.get('quantity', 1)
                })
        
        return len(out_of_stock) == 0, out_of_stock
