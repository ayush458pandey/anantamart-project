"""Tests for the brand admin product inline and catalogue visibility rules.

The brand admin shows a read-only inline of the products linked to a brand.
Products reach a brand either through the ``brand_ref`` FK (current) or the
legacy ``brand`` text field, so both paths are covered here.

Run with:
    python -m pytest tests/test_brand_admin_products.py -v
"""
import pytest
from django.contrib.admin.sites import AdminSite
from django.contrib.auth.models import User
from django.test import RequestFactory

from apps.products.admin import BrandProductInline
from apps.products.models import Brand, Category, Product

PRODUCTS_URL = '/api/products/'


@pytest.fixture
def category(db):
    return Category.objects.create(name='Stationery')


@pytest.fixture
def admin_request(db):
    request = RequestFactory().get('/admin/products/brand/')
    request.user = User.objects.create_superuser(
        username='admin', email='admin@example.com', password='password'
    )
    return request


@pytest.fixture
def inline():
    return BrandProductInline(Product, AdminSite())


def _products_for(inline, request, brand):
    inline.parent_obj = brand
    return set(inline.get_queryset(request))


def _product(category, name, sku, **kwargs):
    return Product.objects.create(
        name=name,
        sku=sku,
        description='Test product.',
        category=category,
        base_price='10.00',
        **kwargs,
    )


def test_inline_shows_products_linked_by_brand_ref(inline, admin_request, category):
    brand = Brand.objects.create(name='Linked brand')
    product = _product(
        category, 'Linked product', 'LINKED-1', brand_ref=brand, brand=brand.name
    )

    assert product in _products_for(inline, admin_request, brand)


def test_inline_shows_products_linked_only_by_legacy_brand_text(
    inline, admin_request, category
):
    brand = Brand.objects.create(name='Legacy brand')
    product = _product(category, 'Legacy product', 'LEGACY-1', brand='Legacy brand')

    assert product in _products_for(inline, admin_request, brand)


def test_inline_excludes_products_from_other_brands(inline, admin_request, category):
    brand = Brand.objects.create(name='Target brand')
    other_brand = Brand.objects.create(name='Other brand')
    other_product = _product(
        category, 'Other product', 'OTHER-1', brand_ref=other_brand, brand=other_brand.name
    )

    assert other_product not in _products_for(inline, admin_request, brand)


def test_inline_is_empty_without_a_saved_brand(inline, admin_request):
    inline.parent_obj = None

    assert not inline.get_queryset(admin_request).exists()


def test_product_list_hides_products_from_inactive_brands(client, category):
    active_brand = Brand.objects.create(name='Active brand')
    inactive_brand = Brand.objects.create(name='Inactive brand', is_active=False)
    active_product = _product(
        category, 'Active branded product', 'ACTIVE-BRAND-1',
        brand_ref=active_brand, brand=active_brand.name,
    )
    inactive_product = _product(
        category, 'Inactive branded product', 'INACTIVE-BRAND-1',
        brand_ref=inactive_brand, brand=inactive_brand.name,
    )
    unbranded_product = _product(category, 'Unbranded product', 'UNBRANDED-1')

    response = client.get(PRODUCTS_URL)

    assert response.status_code == 200
    names = {item['name'] for item in response.json()}
    assert active_product.name in names
    assert unbranded_product.name in names
    assert inactive_product.name not in names
