"""Tests for the server-side search endpoint and catalogue cache invalidation.

Run with:
    python -m pytest tests/test_catalogue_search_and_cache.py -v
"""
import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.products.models import Brand, Category, Product, ProductTag

SEARCH_URL = '/api/products/search/'
PRODUCTS_URL = '/api/products/'


@pytest.fixture
def category(db):
    return Category.objects.create(name='Stationery')


@pytest.fixture
def brand(db):
    return Brand.objects.create(name='Apsara')


@pytest.fixture
def product(category, brand):
    return Product.objects.create(
        name='Apsara Eraser', sku='APS-ER-001', description='Non-dust eraser.',
        category=category, brand_ref=brand, base_price='5.00',
        stock=10, is_active=True,
    )


@pytest.fixture
def anonymous_client():
    return APIClient()


@pytest.mark.django_db
def test_search_matches_name(anonymous_client, product):
    response = anonymous_client.get(SEARCH_URL, {'q': 'eraser'})

    assert response.status_code == 200
    body = response.json()
    assert body['count'] == 1
    assert body['results'][0]['sku'] == 'APS-ER-001'


@pytest.mark.django_db
def test_search_matches_sku_and_brand(anonymous_client, product):
    assert anonymous_client.get(SEARCH_URL, {'q': 'APS-ER'}).json()['count'] == 1
    assert anonymous_client.get(SEARCH_URL, {'q': 'Apsara'}).json()['count'] == 1


@pytest.mark.django_db
def test_search_returns_lightweight_rows(anonymous_client, product):
    row = anonymous_client.get(SEARCH_URL, {'q': 'eraser'}).json()['results'][0]

    assert set(row) == {
        'id', 'name', 'slug', 'sku', 'image_url', 'base_price', 'mrp',
        'price_on_request', 'unit', 'category_name', 'brand_name',
    }


@pytest.mark.django_db
def test_empty_query_returns_no_results(anonymous_client, product):
    response = anonymous_client.get(SEARCH_URL)

    assert response.status_code == 200
    assert response.json() == {'results': [], 'count': 0}


@pytest.mark.django_db
def test_search_hides_draft_products(anonymous_client, category):
    Product.objects.create(
        name='Draft Eraser', sku='DRAFT-1', description='x',
        category=category, base_price='5.00', is_active=False,
    )

    assert anonymous_client.get(SEARCH_URL, {'q': 'eraser'}).json()['count'] == 0


@pytest.mark.django_db
def test_search_respects_limit(anonymous_client, category):
    for i in range(5):
        Product.objects.create(
            name=f'Eraser {i}', sku=f'ER-{i}', description='x',
            category=category, base_price='5.00', is_active=True,
        )

    body = anonymous_client.get(SEARCH_URL, {'q': 'eraser', 'limit': 2}).json()
    assert body['count'] == 2


@pytest.mark.django_db
def test_editing_a_product_clears_the_catalogue_cache(anonymous_client, product):
    """A product edit must not stay stale for the 5-minute cache window."""
    first = anonymous_client.get(PRODUCTS_URL)
    assert first.status_code == 200

    product.name = 'Renamed Eraser'
    product.save()

    second = anonymous_client.get(PRODUCTS_URL)
    rows = second.json()
    rows = rows['results'] if isinstance(rows, dict) else rows
    assert [row['name'] for row in rows] == ['Renamed Eraser']


@pytest.mark.django_db
def test_editing_a_brand_clears_the_catalogue_cache(anonymous_client, product, brand):
    anonymous_client.get(PRODUCTS_URL)

    brand.name = 'Apsara Pens'
    brand.save()

    second = anonymous_client.get(PRODUCTS_URL)
    rows = second.json()
    rows = rows['results'] if isinstance(rows, dict) else rows
    assert rows[0]['brand_name'] == 'Apsara Pens'


@pytest.mark.django_db
def test_editing_a_tag_clears_the_catalogue_cache(anonymous_client, product):
    anonymous_client.get(PRODUCTS_URL)

    tag = ProductTag.objects.create(name='Eco Friendly')
    product.tags.add(tag)

    second = anonymous_client.get(PRODUCTS_URL)
    rows = second.json()
    rows = rows['results'] if isinstance(rows, dict) else rows
    assert [t['name'] for t in rows[0]['tag_list']] == ['Eco Friendly']
