from rest_framework import viewsets, status
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, IsAdminUser
from .models import Order
from .serializers import OrderSerializer
from apps.products.models import Product
from .services import OrderService, PaymentService, StockService
import logging
import razorpay

logger = logging.getLogger(__name__)


class OrderViewSet(viewsets.ModelViewSet):
    """Customer order history.

    Customers may only read their own orders and cancel them before shipping.
    Everything else (editing totals, changing status, deleting) is an admin
    action, so the generic update/partial_update/destroy routes are disabled.
    """

    serializer_class = OrderSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ['get', 'post', 'head', 'options']

    def get_queryset(self):
        queryset = Order.objects.prefetch_related('items__product')
        user = self.request.user
        if user.is_staff:
            return queryset
        return queryset.filter(user=user)

    def create(self, request):
        """Create a new order using the service layer."""
        items_data = request.data.get('items', [])
        if not items_data:
            return Response(
                {'error': 'No items provided'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Only non-price fields are taken from the request. Subtotal, discount,
        # tax and total are computed server-side from the cart lines.
        order_data = {
            'delivery_address': request.data.get('delivery_address'),
            'delivery_option': request.data.get('delivery_option'),
            'scheduled_date': request.data.get('scheduled_date'),
            'payment_method': request.data.get('payment_method'),
            'transaction_id': request.data.get('transaction_id'),
            'buyer_state': request.data.get('buyer_state'),
            'buyer_gstin': request.data.get('buyer_gstin'),
            'buyer_business_name': request.data.get('buyer_business_name'),
        }

        # Idempotency key from header or body
        idempotency_key = (
            request.headers.get('Idempotency-Key')
            or request.data.get('idempotency_key')
        )

        try:
            order = OrderService.create_order(
                user=request.user,
                items_data=items_data,
                order_data=order_data,
                allow_backorder=request.data.get('allow_backorder', False),
                idempotency_key=idempotency_key,
            )
            serializer = self.get_serializer(order)
            return Response(serializer.data, status=status.HTTP_201_CREATED)

        except Product.DoesNotExist:
            return Response(
                {'error': 'One or more products not found'},
                status=status.HTTP_404_NOT_FOUND
            )
        except ValueError as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )
        except Exception:
            logger.exception('Order creation failed for user %s', request.user.id)
            return Response(
                {'error': 'Could not place the order. Please try again.'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    @action(detail=True, methods=['post'], permission_classes=[IsAdminUser])
    def update_status(self, request, pk=None):
        """Update order status (staff only)."""
        order = self.get_object()
        new_status = request.data.get('status')

        if not new_status:
            return Response(
                {'error': 'Status is required'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            order = OrderService.update_order_status(order, new_status)
        except ValueError as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        serializer = self.get_serializer(order)
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        """Cancel an order before it ships and restore its stock."""
        order = self.get_object()
        try:
            order = OrderService.cancel_order(order)
        except ValueError as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        serializer = self.get_serializer(order)
        return Response(serializer.data)


# STOCK VALIDATION BEFORE PAYMENT
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def validate_stock(request):
    """
    Validate that all items have sufficient stock before initiating payment.
    Endpoint: POST /api/orders/validate-stock/
    Body: { "items": [{"product_id": 1, "quantity": 2}, ...] }
    """
    items = request.data.get('items', [])
    if not items:
        return Response({'error': 'No items provided'}, status=status.HTTP_400_BAD_REQUEST)
    
    try:
        is_valid, out_of_stock = StockService.validate_stock(items)
        
        if not is_valid:
            names = ', '.join([
                f"{i['name']} (available: {i['available']}, requested: {i['requested']})"
                for i in out_of_stock
            ])
            return Response(
                {'error': f'Insufficient stock for: {names}', 'out_of_stock': out_of_stock},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        return Response({'status': 'ok', 'message': 'All items in stock'}, status=status.HTTP_200_OK)
    
    except Exception:
        logger.exception('Stock validation failed for user %s', request.user.id)
        return Response(
            {'error': 'Could not validate stock. Please try again.'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


# RAZORPAY PAYMENT INTEGRATION
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_razorpay_order(request):
    """
    Create a Razorpay order for the authenticated user's cart.

    The amount is computed server-side from the cart lines, so a crafted
    request cannot pay Rs.1 for a Rs.50,000 order.

    Endpoint: POST /api/orders/payment/create/
    """
    from apps.cart.models import Cart
    from . import pricing

    cart = Cart.objects.filter(user=request.user).prefetch_related(
        'items__product', 'items__variant_ref'
    ).first()
    if not cart or not cart.items.exists():
        return Response(
            {'error': 'Your cart is empty.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    lines = []
    for item in cart.items.all():
        if not item.product.is_active:
            return Response(
                {'error': f'{item.product.name} is no longer available.'},
                status=status.HTTP_400_BAD_REQUEST
            )
        lines.append({
            'unit_price': item.unit_price,
            'quantity': item.quantity,
            'tax_rate': item.product.tax_rate,
        })

    totals = pricing.compute_totals(
        lines,
        delivery_option=request.data.get('delivery_option'),
        buyer_state=request.data.get('buyer_state') or '',
    )

    try:
        result = PaymentService.create_razorpay_order(totals['total'])
        return Response(result, status=status.HTTP_200_OK)

    except ValueError as e:
        return Response(
            {'error': f'{str(e)}. Please contact support.'},
            status=status.HTTP_503_SERVICE_UNAVAILABLE
        )
    except Exception:
        logger.exception('Razorpay order creation failed for user %s', request.user.id)
        return Response(
            {'error': 'Payment initialization failed. Please try again.'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def verify_razorpay_payment(request):
    """
    Verify Razorpay payment signature and record the verified payment.

    Endpoint: POST /api/orders/payment/verify/
    Body: {
        "razorpay_order_id": "order_xxx",
        "razorpay_payment_id": "pay_xxx",
        "razorpay_signature": "signature_xxx"
    }
    """
    razorpay_order_id = request.data.get('razorpay_order_id')
    razorpay_payment_id = request.data.get('razorpay_payment_id')
    razorpay_signature = request.data.get('razorpay_signature')

    if not all([razorpay_order_id, razorpay_payment_id, razorpay_signature]):
        return Response(
            {'error': 'Missing payment details'},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        result = PaymentService.verify_razorpay_payment(
            razorpay_order_id, razorpay_payment_id, razorpay_signature,
            user=request.user,
        )
        return Response(result, status=status.HTTP_200_OK)

    except razorpay.errors.SignatureVerificationError:
        return Response(
            {'error': 'Invalid payment signature. Payment verification failed.'},
            status=status.HTTP_400_BAD_REQUEST
        )
    except ValueError as e:
        return Response(
            {'error': str(e)},
            status=status.HTTP_503_SERVICE_UNAVAILABLE
        )
    except Exception:
        logger.exception('Razorpay verification failed for user %s', request.user.id)
        return Response(
            {'error': 'Payment verification failed. Please try again.'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )
