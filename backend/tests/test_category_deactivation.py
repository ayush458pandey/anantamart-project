"""Tests for deactivating a category.

Deactivating a category means "we no longer sell this", so the storefront must
stop showing the category, its products and its filter options, while staff
keep full visibility for management.

Run with:
    python -m pytest tests/test_category_deactivation.py -v
"""
import pytest
from django.contrib.auth.models import User
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.products.models import Category, Product

CATEGORIES_URL = '/api/categories/'
PRODUCTS_URL = '/api/products/'


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def active_category(db):
    return Category.objects.create(name='Stationery')


@pytest.fixture
def inactive_category(db):
    return Category.objects.create(name='Discontinued', is_active=False)


@pytest.fixture
def product_in_inactive_category(inactive_category):
    return Product.objects.create(
        name='Old Eraser',
        sku='OLD-ER-001',
        description='No longer sold.',
        category=inactive_category,
        base_price='5.00',
        is_active=True,
    )


@pytest.fixture
def product_in_active_category(active_category):
    return Product.objects.create(
        name='New Eraser',
        sku='NEW-ER-001',
        description='Currently sold.',
        category=active_category,
        base_price='5.00',
        is_active=True,
    )


@pytest.fixture
def anonymous_client():
    return APIClient()


@pytest.fixture
def staff_client(db):
    user = User.objects.create_user(
        username='staff', password='test-pass-123', is_staff=True
    )
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _results(response):
    body = response.json()
    return body['results'] if isinstance(body, dict) else body


# ---------------------------------------------------------------------------
# category list
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_public_category_list_hides_inactive_categories(
    anonymous_client, active_category, inactive_category
):
    response = anonymous_client.get(CATEGORIES_URL)

    assert response.status_code == 200
    names = {c['name'] for c in _results(response)}
    assert names == {'Stationery'}


@pytest.mark.django_db
def test_staff_can_request_inactive_categories(
    staff_client, active_category, inactive_category
):
    response = staff_client.get(CATEGORIES_URL, {'include_inactive': 'true'})

    assert response.status_code == 200
    names = {c['name'] for c in _results(response)}
    assert names == {'Stationery', 'Discontinued'}


@pytest.mark.django_db
def test_anonymous_cannot_request_inactive_categories(
    anonymous_client, active_category, inactive_category
):
    response = anonymous_client.get(CATEGORIES_URL, {'include_inactive': 'true'})

    assert response.status_code == 200
    names = {c['name'] for c in _results(response)}
    assert names == {'Stationery'}


@pytest.mark.django_db
def test_public_cannot_open_inactive_category_subcategories(
    anonymous_client, inactive_category
):
    response = anonymous_client.get(f'{CATEGORIES_URL}{inactive_category.id}/subcategories/')

    assert response.status_code == 404


# ---------------------------------------------------------------------------
# products
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_public_product_list_hides_products_of_inactive_category(
    anonymous_client, product_in_active_category, product_in_inactive_category
):
    response = anonymous_client.get(PRODUCTS_URL)

    assert response.status_code == 200
    skus = {p['sku'] for p in _results(response)}
    assert skus == {'NEW-ER-001'}


@pytest.mark.django_db
def test_staff_product_list_still_shows_products_of_inactive_category(
    staff_client, product_in_active_category, product_in_inactive_category
):
    response = staff_client.get(PRODUCTS_URL)

    assert response.status_code == 200
    skus = {p['sku'] for p in _results(response)}
    assert skus == {'NEW-ER-001', 'OLD-ER-001'}


@pytest.mark.django_db
def test_public_filter_options_are_empty_for_inactive_category(
    anonymous_client, product_in_inactive_category
):
    response = anonymous_client.get(
        f'{PRODUCTS_URL}filter_options/',
        {'category': product_in_inactive_category.category_id},
    )

    assert response.status_code == 200
    assert response.json()['brands'] == []


# ---------------------------------------------------------------------------
# admin action
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_admin_deactivate_action_hides_category_and_clears_cache(
    anonymous_client, active_category
):
    from django.contrib.admin.sites import AdminSite
    from django.test import RequestFactory

    from apps.products.admin import CategoryAdmin

    # Warm the cache with the category still visible.
    assert anonymous_client.get(CATEGORIES_URL).json()[0]['name'] == 'Stationery'

    admin_user = User.objects.create_superuser(
        username='admin', email='admin@example.com', password='password'
    )
    request = RequestFactory().post('/admin/products/category/')
    request.user = admin_user
    request._messages = type(
        'Messages', (), {'add': lambda *a, **k: None}
    )()

    model_admin = CategoryAdmin(Category, AdminSite())
    model_admin.deactivate_categories(request, Category.objects.all())

    active_category.refresh_from_db()
    assert active_category.is_active is False
    assert anonymous_client.get(CATEGORIES_URL).json() == []


@pytest.mark.django_db
def test_saving_category_clears_cached_list(anonymous_client, active_category):
    """The admin list checkbox saves via obj.save(), which must bust the cache."""
    assert anonymous_client.get(CATEGORIES_URL).json()[0]['name'] == 'Stationery'

    active_category.is_active = False
    active_category.save()

    assert anonymous_client.get(CATEGORIES_URL).json() == []
