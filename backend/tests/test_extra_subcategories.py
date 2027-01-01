"""Products can be listed under more than one subcategory.

The home ``subcategory`` FK stays the single value the breadcrumb and the
write API use; ``extra_subcategories`` is an optional M2M that only widens
which subcategory listings include the product.
"""
from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.products.models import Category, Product, Subcategory
from apps.products.serializers import ProductSerializer, ProductWriteSerializer


@pytest.fixture
def catalogue(db):
    beauty = Category.objects.create(name='Cosmetics')
    eye_care = Subcategory.objects.create(name='Eye Care', category=beauty)
    traditional = Subcategory.objects.create(name='Traditional Beauty', category=beauty)
    other = Category.objects.create(name='Kitchen')
    cookware = Subcategory.objects.create(name='Cookware', category=other)

    product = Product.objects.create(
        name='Neckline Kajal',
        sku='NK-KAJAL-1',
        description='Kajal for the waterline.',
        category=beauty,
        subcategory=eye_care,
        base_price=Decimal('120.00'),
        stock=10,
        moq=1,
        case_size=1,
        is_active=True,
    )
    return {
        'beauty': beauty,
        'eye_care': eye_care,
        'traditional': traditional,
        'cookware': cookware,
        'product': product,
    }


def _client():
    return APIClient()


def _rows(payload):
    """The list endpoint is paginated in production and plain in tests."""
    return payload.get('results', payload) if isinstance(payload, dict) else payload


# ---------------------------------------------------------------------------
# write serializer
# ---------------------------------------------------------------------------

def test_write_serializer_accepts_extra_subcategory_names(catalogue):
    data = {
        'name': 'Neckline Kajal Pro',
        'sku': 'NK-KAJAL-2',
        'description': 'Kajal.',
        'category_name': 'Cosmetics',
        'subcategory_name': 'Eye Care',
        'extra_subcategory_names': ['Traditional Beauty'],
        'base_price': '150.00',
        'moq': 1,
        'case_size': 1,
        'unit': 'Piece',
        'tax_rate': '18.00',
    }
    serializer = ProductWriteSerializer(data=data)
    assert serializer.is_valid(), serializer.errors
    product = serializer.save()

    assert product.subcategory == catalogue['eye_care']
    assert list(product.extra_subcategories.all()) == [catalogue['traditional']]


def test_write_serializer_rejects_unknown_extra_subcategory(catalogue):
    data = {
        'name': 'Kajal X',
        'sku': 'NK-KAJAL-3',
        'description': 'Kajal.',
        'category_name': 'Cosmetics',
        'subcategory_name': 'Eye Care',
        'extra_subcategory_names': ['Does Not Exist'],
        'base_price': '150.00',
        'moq': 1,
        'case_size': 1,
        'unit': 'Piece',
        'tax_rate': '18.00',
    }
    serializer = ProductWriteSerializer(data=data)
    assert not serializer.is_valid()
    error = serializer.errors['extra_subcategory_names'][0]
    assert error['code'] == 'subcategory_not_found'


def test_extra_subcategory_from_another_category_is_rejected(catalogue):
    data = {
        'name': 'Kajal Y',
        'sku': 'NK-KAJAL-4',
        'description': 'Kajal.',
        'category_name': 'Cosmetics',
        'subcategory_name': 'Eye Care',
        'extra_subcategory_names': ['Cookware'],
        'base_price': '150.00',
        'moq': 1,
        'case_size': 1,
        'unit': 'Piece',
        'tax_rate': '18.00',
    }
    serializer = ProductWriteSerializer(data=data)
    assert not serializer.is_valid()
    assert 'extra_subcategory_names' in serializer.errors


def test_home_subcategory_listed_as_extra_is_deduplicated(catalogue):
    data = {
        'name': 'Kajal Z',
        'sku': 'NK-KAJAL-5',
        'description': 'Kajal.',
        'category_name': 'Cosmetics',
        'subcategory_name': 'Eye Care',
        'extra_subcategory_names': ['Eye Care'],
        'base_price': '150.00',
        'moq': 1,
        'case_size': 1,
        'unit': 'Piece',
        'tax_rate': '18.00',
    }
    serializer = ProductWriteSerializer(data=data)
    assert serializer.is_valid(), serializer.errors
    product = serializer.save()
    assert list(product.extra_subcategories.all()) == []


# ---------------------------------------------------------------------------
# read serializer
# ---------------------------------------------------------------------------

def test_serializer_exposes_home_and_extra_subcategory_ids(catalogue):
    product = catalogue['product']
    product.extra_subcategories.add(catalogue['traditional'])

    data = ProductSerializer(product).data

    assert data['subcategory'] == catalogue['eye_care'].id
    assert data['subcategory_name'] == 'Eye Care'
    # Home comes first so callers can use the head as the primary value.
    assert data['subcategory_ids'] == [catalogue['eye_care'].id, catalogue['traditional'].id]
    assert [s['name'] for s in data['extra_subcategories']] == ['Traditional Beauty']


def test_serializer_subcategory_ids_has_no_duplicates(catalogue):
    product = catalogue['product']
    # Even if someone links the home subcategory as an extra, ids stay unique.
    product.extra_subcategories.add(catalogue['eye_care'], catalogue['traditional'])

    data = ProductSerializer(product).data

    assert data['subcategory_ids'] == [catalogue['eye_care'].id, catalogue['traditional'].id]


# ---------------------------------------------------------------------------
# listing endpoint
# ---------------------------------------------------------------------------

def test_subcategory_filter_includes_extra_subcategory_products(catalogue):
    product = catalogue['product']
    product.extra_subcategories.add(catalogue['traditional'])

    client = _client()
    url = reverse('products-list') if False else '/api/products/'

    home = client.get(url, {'subcategories': catalogue['eye_care'].id})
    extra = client.get(url, {'subcategories': catalogue['traditional'].id})

    assert home.status_code == 200
    assert extra.status_code == 200
    home_ids = [row['id'] for row in _rows(home.json())]
    extra_ids = [row['id'] for row in _rows(extra.json())]

    assert product.id in home_ids
    assert product.id in extra_ids


def test_unrelated_subcategory_does_not_include_product(catalogue):
    product = catalogue['product']
    product.extra_subcategories.add(catalogue['traditional'])

    client = _client()
    response = client.get('/api/products/', {'subcategories': catalogue['cookware'].id})
    assert response.status_code == 200
    ids = [row['id'] for row in _rows(response.json())]
    assert product.id not in ids


def test_product_is_not_duplicated_when_matched_twice(catalogue):
    product = catalogue['product']
    product.extra_subcategories.add(catalogue['eye_care'])

    client = _client()
    response = client.get('/api/products/', {'subcategories': catalogue['eye_care'].id})
    ids = [row['id'] for row in _rows(response.json())]
    assert ids.count(product.id) == 1
