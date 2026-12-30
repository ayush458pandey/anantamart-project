"""Tests for the storefront catalogue list endpoint.

Covers the trimmed list serializer, the ``?page_size=`` escape hatch that lets
the storefront pull the whole catalogue in one request, and the server-side
price range filters.

Run with:
    python -m pytest tests/test_product_list_catalogue.py -v
"""
import pytest
from rest_framework.test import APIClient

from apps.products.models import Category, Product
from apps.products.serializers import ProductSerializer

PRODUCTS_URL = '/api/products/'

DETAIL_ONLY_FIELDS = ('images', 'brand_logo', 'tiers', 'available_colors')


@pytest.fixture
def category(db):
    return Category.objects.create(name='Stationery')


@pytest.fixture
def products(category):
    return [
        Product.objects.create(
            name=f'Item {i}',
            sku=f'SKU-{i}',
            description='x',
            category=category,
            base_price=f'{i * 10}.00',
            mrp=f'{i * 20}.00',
            is_active=True,
        )
        for i in (1, 2, 3)
    ]


@pytest.fixture
def anonymous_client():
    return APIClient()


def results_of(response):
    body = response.json()
    return body['results'] if isinstance(body, dict) else body


@pytest.mark.django_db
def test_list_omits_detail_only_fields(anonymous_client, products):
    response = anonymous_client.get(PRODUCTS_URL)

    assert response.status_code == 200
    for row in results_of(response):
        for field in DETAIL_ONLY_FIELDS:
            assert field not in row, field
        # Fields the grid, filters and comparison view read must stay.
        for field in ('id', 'name', 'slug', 'sku', 'base_price', 'image_url',
                      'tag_list', 'variants', 'key_features_list'):
            assert field in row, field


@pytest.mark.django_db
def test_detail_keeps_full_serializer_shape(anonymous_client, products):
    response = anonymous_client.get(f'{PRODUCTS_URL}{products[0].id}/')

    assert response.status_code == 200
    expected = ProductSerializer(
        products[0], context={'request': response.wsgi_request}
    ).data
    assert set(response.json().keys()) == set(expected.keys())


@pytest.mark.django_db
def test_page_size_returns_whole_catalogue_in_one_page(anonymous_client, products):
    response = anonymous_client.get(PRODUCTS_URL, {'page_size': 1000})

    assert response.status_code == 200
    body = response.json()
    assert body['count'] == 3
    assert body['next'] is None
    assert len(body['results']) == 3


@pytest.mark.django_db
def test_page_size_is_capped(anonymous_client, products):
    response = anonymous_client.get(PRODUCTS_URL, {'page_size': 999999})

    assert response.status_code == 200
    assert len(response.json()['results']) == 3


@pytest.mark.django_db
def test_price_range_filters(anonymous_client, products):
    response = anonymous_client.get(
        PRODUCTS_URL, {'min_price': '15', 'max_price': '25'}
    )

    assert response.status_code == 200
    assert [p['sku'] for p in results_of(response)] == ['SKU-2']


@pytest.mark.django_db
def test_invalid_price_is_ignored(anonymous_client, products):
    response = anonymous_client.get(PRODUCTS_URL, {'min_price': 'abc'})

    assert response.status_code == 200
    assert len(results_of(response)) == 3


@pytest.mark.django_db
def test_catalogue_keeps_its_cache_headers(anonymous_client, products):
    """The 5-minute server cache must survive NoCacheAPIMiddleware."""
    response = anonymous_client.get(PRODUCTS_URL)

    assert response.status_code == 200
    assert 'max-age=300' in response['Cache-Control']
    assert 'no-store' not in response['Cache-Control']


@pytest.mark.django_db
def test_uncached_api_response_is_still_no_store(anonymous_client, products):
    response = anonymous_client.get(f'{PRODUCTS_URL}{products[0].id}/')

    assert response.status_code == 200
    assert 'no-store' in response['Cache-Control']


@pytest.mark.django_db
def test_staff_list_does_not_poison_the_public_cache(products):
    """Staff see deactivated categories; that must not leak to anonymous users."""
    from django.contrib.auth.models import User
    from django.core.cache import cache

    cache.clear()
    hidden = Category.objects.create(name='Hidden', is_active=False)
    Product.objects.create(
        name='Secret', sku='SEC-1', description='x', category=hidden,
        base_price='10.00', is_active=True,
    )
    staff = User.objects.create_user(username='staff', password='x', is_staff=True)
    staff_client = APIClient()
    staff_client.force_authenticate(user=staff)

    staff_response = staff_client.get(PRODUCTS_URL)
    assert 'SEC-1' in [p['sku'] for p in results_of(staff_response)]
    assert 'no-store' in staff_response['Cache-Control']

    anon_response = APIClient().get(PRODUCTS_URL)
    assert 'SEC-1' not in [p['sku'] for p in results_of(anon_response)]
    assert 'max-age=300' in anon_response['Cache-Control']
