"""Order confirmation emails must not render customer-supplied markup.

The receipt is built by string interpolation and is also delivered to the store
admin, so an unescaped variant label or delivery address is a stored-XSS /
phishing vector inside the admin's inbox.
"""
import pytest
from django.contrib.auth.models import User

from apps.orders.models import Order, OrderItem
from apps.orders.utils import _build_order_email_html
from apps.products.models import Category, Product


@pytest.fixture
def order(db):
    user = User.objects.create_user(
        username='buyer', email='buyer@anantamart.test', password='test-pass-123'
    )
    return Order.objects.create(
        user=user,
        order_number='AM-1001',
        subtotal='100.00',
        cgst='9.00',
        sgst='9.00',
        total='118.00',
        delivery_address='12 Main Street, Pune',
        delivery_option='standard',
        payment_method='upi',
    )


@pytest.fixture
def product(db):
    category = Category.objects.create(name='Test Category')
    return Product.objects.create(
        name='Widget',
        sku='WID-001',
        description='A widget.',
        category=category,
        base_price='100.00',
        stock=10,
    )


@pytest.mark.django_db
def test_delivery_address_markup_is_escaped(order):
    order.delivery_address = '<script>alert("xss")</script>'
    order.save()

    html = _build_order_email_html(order)

    assert '<script>' not in html
    assert '&lt;script&gt;' in html


@pytest.mark.django_db
def test_delivery_address_link_injection_is_escaped(order):
    order.delivery_address = '<a href="https://evil.example">Pay here</a>'
    order.save()

    html = _build_order_email_html(order)

    assert '<a href="https://evil.example">' not in html
    assert '&lt;a href=' in html


@pytest.mark.django_db
def test_variant_label_markup_is_escaped(order, product):
    OrderItem.objects.create(
        order=order,
        product=product,
        product_name='Widget',
        variant='<img src=x onerror=alert(1)>',
        quantity=1,
        price='100.00',
        total='100.00',
    )

    html = _build_order_email_html(order)

    assert '<img src=x' not in html
    assert '&lt;img src=x' in html


@pytest.mark.django_db
def test_customer_name_markup_is_escaped(order):
    order.user.first_name = '<b>Bold</b>'
    order.user.save()

    html = _build_order_email_html(order)

    assert '<b>Bold</b>' not in html
    assert '&lt;b&gt;Bold&lt;/b&gt;' in html


@pytest.mark.django_db
def test_plain_values_are_still_rendered(order):
    """Escaping must not mangle ordinary content."""
    html = _build_order_email_html(order)

    assert '12 Main Street, Pune' in html
    assert 'AM-1001' in html
