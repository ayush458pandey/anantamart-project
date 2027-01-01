"""Tests for price-on-request products.

A product flagged `price_on_request` must not expose its price to the public
API, must not be addable to the cart, and must not be orderable. Staff still
see the price so the catalogue can be managed.

Run with:
    python -m pytest tests/test_price_on_request.py -v
"""
import pytest
from django.contrib.auth.models import User
from rest_framework.test import APIClient

from apps.products.models import Category, Product

PRODUCTS_URL = '/api/products/'
CART_ADD_URL = '/api/cart/add/'
ORDERS_URL = '/api/orders/'


@pytest.fixture
def category(db):
    return Category.objects.create(name='Stationery')


@pytest.fixture
def hidden_price_product(category):
    return Product.objects.create(
        name='Premium Item', sku='PR-001', description='x',
        category=category, base_price='500.00', mrp='700.00',
        stock=10, is_active=True, price_on_request=True,
    )


@pytest.fixture
def normal_product(category):
    return Product.objects.create(
        name='Normal Item', sku='NM-001', description='x',
        category=category, base_price='100.00', mrp='150.00',
        stock=10, is_active=True,
    )


@pytest.fixture
def anonymous_client():
    return APIClient()


@pytest.fixture
def buyer_client(db):
    user = User.objects.create_user(
        username='buyer', password='test-pass-123', is_staff=False,
    )
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def staff_client(db):
    user = User.objects.create_user(
        username='staff', password='test-pass-123', is_staff=True,
    )
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def results_of(response):
    body = response.json()
    return body['results'] if isinstance(body, dict) else body


@pytest.mark.django_db
def test_public_list_hides_the_price(anonymous_client, hidden_price_product):
    row = results_of(anonymous_client.get(PRODUCTS_URL))[0]

    assert row['price_on_request'] is True
    assert row['base_price'] is None
    assert row['mrp'] is None


@pytest.mark.django_db
def test_public_detail_hides_the_price(anonymous_client, hidden_price_product):
    body = anonymous_client.get(f'{PRODUCTS_URL}{hidden_price_product.id}/').json()

    assert body['price_on_request'] is True
    assert body['base_price'] is None
    assert body['mrp'] is None


@pytest.mark.django_db
def test_normal_product_still_shows_its_price(anonymous_client, normal_product):
    row = results_of(anonymous_client.get(PRODUCTS_URL))[0]

    assert row['price_on_request'] is False
    assert row['base_price'] == '100.00'


@pytest.mark.django_db
def test_staff_still_see_the_price(staff_client, hidden_price_product):
    body = staff_client.get(f'{PRODUCTS_URL}{hidden_price_product.id}/').json()

    assert body['base_price'] == '500.00'
    assert body['mrp'] == '700.00'


@pytest.mark.django_db
def test_search_hides_the_price(anonymous_client, hidden_price_product):
    row = anonymous_client.get(
        '/api/products/search/', {'q': 'Premium'}
    ).json()['results'][0]

    assert row['price_on_request'] is True
    assert row['base_price'] is None


@pytest.mark.django_db
def test_price_on_request_product_cannot_be_added_to_cart(
    buyer_client, hidden_price_product,
):
    response = buyer_client.post(
        CART_ADD_URL,
        {'product_id': hidden_price_product.id, 'quantity': 1},
        format='json',
    )

    assert response.status_code == 400
    assert 'price on request' in response.json()['error'].lower()


@pytest.mark.django_db
def test_price_on_request_product_cannot_be_ordered(buyer_client, hidden_price_product):
    response = buyer_client.post(
        ORDERS_URL,
        {
            'items': [{'product_id': hidden_price_product.id, 'quantity': 1}],
            'delivery_address': '1 Test Street',
            'delivery_option': 'standard',
            'payment_method': 'upi',
        },
        format='json',
    )

    assert response.status_code == 400
    assert 'price on request' in response.json()['error'].lower()
