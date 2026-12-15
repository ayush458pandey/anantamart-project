"""The sitemap must list exactly what the storefront will render.

A sitemap that advertises URLs returning "not found" wastes crawl budget and
erodes trust in the file. These tests pin the visibility rules to the same ones
the storefront applies.
"""
import pytest
from django.contrib.auth.models import User
from rest_framework.test import APIClient

from apps.products.models import Category, Product

SITEMAP_URL = '/sitemap.xml'


@pytest.fixture
def category(db):
    return Category.objects.create(name='Sewing Machines')


@pytest.fixture
def live_product(category):
    return Product.objects.create(
        name='70mm Cloth Cutting Machine',
        sku='CUT-70',
        description='Cuts cloth.',
        category=category,
        base_price='3500.00',
        stock=10,
        is_active=True,
    )


@pytest.mark.django_db
def test_sitemap_lists_a_live_product(live_product):
    response = APIClient().get(SITEMAP_URL)

    assert response.status_code == 200
    body = response.content.decode()
    assert f'/product/{live_product.slug}' in body


@pytest.mark.django_db
def test_sitemap_omits_inactive_products(category):
    Product.objects.create(
        name='Hidden Widget',
        sku='HID-1',
        description='Not for sale.',
        category=category,
        base_price='10.00',
        stock=1,
        is_active=False,
    )

    body = APIClient().get(SITEMAP_URL).content.decode()

    assert '/product/hidden-widget' not in body


@pytest.mark.django_db
def test_sitemap_omits_products_in_an_inactive_category(category):
    category.is_active = False
    category.save()
    Product.objects.create(
        name='Orphan Widget',
        sku='ORP-1',
        description='Category is off.',
        category=category,
        base_price='10.00',
        stock=1,
        is_active=True,
    )

    body = APIClient().get(SITEMAP_URL).content.decode()

    assert '/product/orphan-widget' not in body


@pytest.mark.django_db
def test_sitemap_omits_ai_drafts_awaiting_review(category):
    Product.objects.create(
        name='Pending Draft',
        sku='DRF-1',
        description='Awaiting review.',
        category=category,
        base_price='10.00',
        stock=1,
        is_active=True,
        draft_status='pending',
    )

    body = APIClient().get(SITEMAP_URL).content.decode()

    assert '/product/pending-draft' not in body


@pytest.mark.django_db
def test_sitemap_lists_the_static_pages(live_product):
    body = APIClient().get(SITEMAP_URL).content.decode()

    for path in ['/about', '/careers', '/press', '/blog', '/privacy-policy']:
        assert path in body


@pytest.mark.django_db
def test_sitemap_urls_are_absolute_on_the_storefront_host(live_product):
    """Crawlers need absolute URLs, and they must point at the site, not the API."""
    body = APIClient().get(SITEMAP_URL).content.decode()

    assert 'https://ananta-mart.in/product/' in body
    assert 'api.ananta-mart.in' not in body


@pytest.mark.django_db
def test_sitemap_is_publicly_readable(live_product):
    """No authentication: crawlers arrive anonymously."""
    response = APIClient().get(SITEMAP_URL)

    assert response.status_code == 200
