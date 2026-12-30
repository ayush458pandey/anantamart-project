"""Regression tests for order tampering and server-side pricing.

A logged-in buyer used to be able to PATCH their own order to total=1.00,
payment_status=Paid, status=delivered, DELETE it, or POST update_status to
mark it delivered. Order totals were also copied straight from the request
body. These tests lock the fixed behaviour in.

Run with:
    python -m pytest tests/test_order_security.py -v
"""
from decimal import Decimal

import pytest
from django.contrib.auth.models import User
from rest_framework.test import APIClient

from apps.orders.models import Order
from apps.orders.pricing import compute_totals
from apps.products.models import Category, Product

ORDERS_URL = '/api/orders/'


@pytest.fixture
def category(db):
    return Category.objects.create(name='Stationery')


@pytest.fixture
def product(category):
    return Product.objects.create(
        name='Apsara Eraser', sku='APS-ER-001', description='Eraser.',
        category=category, base_price='100.00', mrp='200.00',
        tax_rate='18.00', stock=50, is_active=True,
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


@pytest.fixture
def staff_client(db):
    user = User.objects.create_user(
        username='staff', password='test-pass-123', is_staff=True,
    )
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def order_payload(product, **overrides):
    payload = {
        'items': [{'product_id': product.id, 'quantity': 2}],
        'delivery_address': '1 Test Street, Kolkata',
        'delivery_option': 'standard',
        'payment_method': 'upi',
    }
    payload.update(overrides)
    return payload


def make_order(buyer, product, **overrides):
    fields = {
        'user': buyer,
        'order_number': 'ORD-TEST-1',
        'subtotal': '200.00',
        'cgst': '15.25',
        'sgst': '15.25',
        'total': '250.00',
        'delivery_address': '1 Test Street',
        'delivery_option': 'standard',
        'payment_method': 'upi',
    }
    fields.update(overrides)
    return Order.objects.create(**fields)


# --- Tampering --------------------------------------------------------------

@pytest.mark.django_db
def test_buyer_cannot_patch_their_own_order(buyer_client, buyer, product):
    order = make_order(buyer, product)

    response = buyer_client.patch(
        f'{ORDERS_URL}{order.id}/',
        {'total': '1.00', 'payment_status': 'Paid', 'status': 'delivered'},
        format='json',
    )

    assert response.status_code == 405
    order.refresh_from_db()
    assert order.total == Decimal('250.00')
    assert order.payment_status == 'Pending'
    assert order.status == 'pending'


@pytest.mark.django_db
def test_buyer_cannot_delete_their_own_order(buyer_client, buyer, product):
    order = make_order(buyer, product)

    response = buyer_client.delete(f'{ORDERS_URL}{order.id}/')

    assert response.status_code == 405
    assert Order.objects.filter(id=order.id).exists()


@pytest.mark.django_db
def test_buyer_cannot_mark_their_own_order_delivered(buyer_client, buyer, product):
    order = make_order(buyer, product)

    response = buyer_client.post(
        f'{ORDERS_URL}{order.id}/update_status/', {'status': 'delivered'}, format='json',
    )

    assert response.status_code == 403
    order.refresh_from_db()
    assert order.status == 'pending'


@pytest.mark.django_db
def test_staff_can_update_order_status(staff_client, buyer, product):
    order = make_order(buyer, product)

    response = staff_client.post(
        f'{ORDERS_URL}{order.id}/update_status/', {'status': 'shipped'}, format='json',
    )

    assert response.status_code == 200
    order.refresh_from_db()
    assert order.status == 'shipped'
    assert order.shipped_at is not None


@pytest.mark.django_db
def test_invalid_status_is_rejected(staff_client, buyer, product):
    order = make_order(buyer, product)

    response = staff_client.post(
        f'{ORDERS_URL}{order.id}/update_status/', {'status': 'teleported'}, format='json',
    )

    assert response.status_code == 400
    order.refresh_from_db()
    assert order.status == 'pending'


# --- Server-side pricing ----------------------------------------------------

@pytest.mark.django_db
def test_client_supplied_totals_are_ignored(buyer_client, product):
    response = buyer_client.post(
        ORDERS_URL,
        order_payload(
            product,
            subtotal='1.00', discount='0.00', cgst='0.00', sgst='0.00',
            total='1.00', payment_status='Paid',
        ),
        format='json',
    )

    assert response.status_code == 201, response.content
    order = Order.objects.get()
    # 2 x 100 = 200, no discount (under 10,000), standard delivery 50.
    assert order.subtotal == Decimal('200.00')
    assert order.discount == Decimal('0.00')
    assert order.delivery_charges == Decimal('50.00')
    assert order.total == Decimal('250.00')
    assert order.payment_status == 'Pending'


@pytest.mark.django_db
def test_payment_status_cannot_be_forced_paid(buyer_client, product):
    response = buyer_client.post(
        ORDERS_URL,
        order_payload(product, payment_status='Paid', transaction_id='pay_fake'),
        format='json',
    )

    assert response.status_code == 201, response.content
    assert Order.objects.get().payment_status == 'Pending'


@pytest.mark.django_db
def test_order_gets_a_sequential_invoice_number(buyer_client, product):
    buyer_client.post(ORDERS_URL, order_payload(product), format='json')
    buyer_client.post(ORDERS_URL, order_payload(product), format='json')

    numbers = list(Order.objects.order_by('id').values_list('invoice_number', flat=True))
    assert all(numbers)
    assert numbers[0].endswith('/00001')
    assert numbers[1].endswith('/00002')


@pytest.mark.django_db
def test_buyer_tax_snapshot_is_stored(buyer_client, product):
    buyer_client.post(
        ORDERS_URL,
        order_payload(
            product,
            buyer_state='Maharashtra',
            buyer_gstin='27AAAAA0000A1Z5',
            buyer_business_name='Acme Traders',
        ),
        format='json',
    )

    order = Order.objects.get()
    assert order.buyer_gstin == '27AAAAA0000A1Z5'
    assert order.buyer_business_name == 'Acme Traders'
    assert order.place_of_supply == 'Maharashtra'


# --- Pricing maths ----------------------------------------------------------

def test_intra_state_order_splits_tax_into_cgst_and_sgst():
    totals = compute_totals(
        [{'unit_price': Decimal('118.00'), 'quantity': 1, 'tax_rate': Decimal('18.00')}],
        delivery_option='standard',
        buyer_state='West Bengal',
    )

    assert totals['cgst'] == Decimal('9.00')
    assert totals['sgst'] == Decimal('9.00')
    assert totals['igst'] == Decimal('0.00')


def test_inter_state_order_uses_igst():
    totals = compute_totals(
        [{'unit_price': Decimal('118.00'), 'quantity': 1, 'tax_rate': Decimal('18.00')}],
        delivery_option='standard',
        buyer_state='Maharashtra',
    )

    assert totals['igst'] == Decimal('18.00')
    assert totals['cgst'] == Decimal('0.00')
    assert totals['sgst'] == Decimal('0.00')


def test_discount_applies_above_ten_thousand():
    totals = compute_totals(
        [{'unit_price': Decimal('12000.00'), 'quantity': 1, 'tax_rate': Decimal('18.00')}],
        delivery_option='express',
        buyer_state='West Bengal',
    )

    assert totals['discount'] == Decimal('1200.00')
    assert totals['delivery_charges'] == Decimal('0.00')
    assert totals['total'] == Decimal('10800.00')


def test_delivery_is_free_above_five_thousand():
    totals = compute_totals(
        [{'unit_price': Decimal('6000.00'), 'quantity': 1, 'tax_rate': Decimal('18.00')}],
        delivery_option='express',
        buyer_state='West Bengal',
    )

    assert totals['delivery_charges'] == Decimal('0.00')


def test_delivery_option_accepts_display_name():
    totals = compute_totals(
        [{'unit_price': Decimal('100.00'), 'quantity': 1, 'tax_rate': Decimal('18.00')}],
        delivery_option='Express Delivery',
        buyer_state='West Bengal',
    )

    assert totals['delivery_option'] == 'express'
    assert totals['delivery_charges'] == Decimal('150.00')
