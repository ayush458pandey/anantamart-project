"""Tests for made-to-order (backorder) behaviour.

A product with stock 0 is no longer refused: the line is accepted, the order is
flagged as a backorder, and it is scheduled for delivery in 7 days. Stock is
not decremented for a backorder line, and cancelling must not invent stock.

Run with:
    python -m pytest tests/test_backorder.py -v
"""
from datetime import timedelta

import pytest
from django.contrib.auth.models import User
from django.utils import timezone
from rest_framework.test import APIClient

from apps.orders.models import Order
from apps.products.models import Category, Product

ORDERS_URL = '/api/orders/'
CART_ADD_URL = '/api/cart/add/'


@pytest.fixture
def category(db):
    return Category.objects.create(name='Stationery')


@pytest.fixture
def sold_out_product(category):
    return Product.objects.create(
        name='Made to Order Item', sku='MTO-001', description='x',
        category=category, base_price='100.00', tax_rate='18.00',
        stock=0, is_active=True,
    )


@pytest.fixture
def in_stock_product(category):
    return Product.objects.create(
        name='In Stock Item', sku='STK-001', description='x',
        category=category, base_price='100.00', tax_rate='18.00',
        stock=10, is_active=True,
    )


@pytest.fixture
def buyer(db):
    return User.objects.create_user(
        username='buyer', password='test-pass-123', is_staff=False,
    )


@pytest.fixture
def buyer_client(buyer):
    client = APIClient()
    client.force_authenticate(user=buyer)
    return client


def order_payload(product, quantity=1):
    return {
        'items': [{'product_id': product.id, 'quantity': quantity}],
        'delivery_address': '1 Test Street, Kolkata',
        'delivery_option': 'standard',
        'payment_method': 'upi',
    }


@pytest.mark.django_db
def test_sold_out_product_can_be_added_to_cart(buyer_client, sold_out_product):
    response = buyer_client.post(
        CART_ADD_URL,
        {'product_id': sold_out_product.id, 'quantity': 1},
        format='json',
    )

    assert response.status_code == 200, response.content


@pytest.mark.django_db
def test_sold_out_product_can_be_ordered(buyer_client, sold_out_product):
    response = buyer_client.post(
        ORDERS_URL, order_payload(sold_out_product), format='json',
    )

    assert response.status_code == 201, response.content
    order = Order.objects.get()
    assert order.is_backorder is True
    assert order.items.first().is_backorder is True


@pytest.mark.django_db
def test_backorder_is_scheduled_seven_days_out(buyer_client, sold_out_product):
    buyer_client.post(ORDERS_URL, order_payload(sold_out_product), format='json')

    order = Order.objects.get()
    assert order.scheduled_date == timezone.localdate() + timedelta(days=7)


@pytest.mark.django_db
def test_in_stock_order_is_not_a_backorder(buyer_client, in_stock_product):
    buyer_client.post(ORDERS_URL, order_payload(in_stock_product), format='json')

    order = Order.objects.get()
    assert order.is_backorder is False
    assert order.items.first().is_backorder is False


@pytest.mark.django_db
def test_backorder_does_not_decrement_stock(buyer_client, sold_out_product):
    buyer_client.post(ORDERS_URL, order_payload(sold_out_product), format='json')

    sold_out_product.refresh_from_db()
    assert sold_out_product.stock == 0


@pytest.mark.django_db
def test_cancelling_a_backorder_does_not_invent_stock(buyer_client, sold_out_product):
    buyer_client.post(ORDERS_URL, order_payload(sold_out_product), format='json')
    order = Order.objects.get()

    response = buyer_client.post(f'{ORDERS_URL}{order.id}/cancel/', {}, format='json')

    assert response.status_code == 200, response.content
    sold_out_product.refresh_from_db()
    assert sold_out_product.stock == 0


@pytest.mark.django_db
def test_validate_stock_accepts_a_sold_out_product(buyer_client, sold_out_product):
    response = buyer_client.post(
        '/api/orders/validate-stock/',
        {'items': [{'product_id': sold_out_product.id, 'quantity': 5}]},
        format='json',
    )

    assert response.status_code == 200, response.content
