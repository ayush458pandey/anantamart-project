"""Tests for tag scoping in /api/products/filter_options/.

A category's tag rail must only show tags that belong to that category (via a
TagGroup linked to the category) or to one of its subcategories. A TagGroup
with no categories assigned is a global group (e.g. "Business Type") and must
not leak into every category's filter options.

Run with:
    python -m pytest tests/test_filter_options_tags.py -v
"""
import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.products.models import (
    Category,
    Product,
    ProductTag,
    Subcategory,
    TagGroup,
)

FILTER_OPTIONS_URL = '/api/products/filter_options/'


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def cosmetics(db):
    return Category.objects.create(name='Cosmetics')


@pytest.fixture
def hardware(db):
    return Category.objects.create(name='Hardware & Tools')


@pytest.fixture
def makeup(cosmetics):
    return Subcategory.objects.create(name='Makeup', category=cosmetics)


@pytest.fixture
def scissors(hardware):
    return Subcategory.objects.create(name='Scissors', category=hardware)


@pytest.fixture
def global_group(db):
    """A group with no categories assigned, like the real 'Business Type'."""
    return TagGroup.objects.create(name='Business Type')


@pytest.fixture
def global_tag(global_group):
    return ProductTag.objects.create(name='Restaurants', group=global_group)


def _tag_names(response):
    body = response.json()
    return {
        tag['name']
        for group in body['tag_groups']
        for tag in group['tags']
    }


@pytest.mark.django_db
def test_global_tag_group_does_not_leak_into_category(client, cosmetics, global_tag):
    response = client.get(FILTER_OPTIONS_URL, {'category': cosmetics.id})

    assert response.status_code == 200
    assert _tag_names(response) == set()


@pytest.mark.django_db
def test_category_shows_only_its_own_subcategory_tags(
    client, cosmetics, hardware, makeup, scissors, global_tag
):
    foundation = ProductTag.objects.create(name='Foundation')
    foundation.subcategories.add(makeup)
    kitchen_scissor = ProductTag.objects.create(name='Kitchen Scissor')
    kitchen_scissor.subcategories.add(scissors)

    response = client.get(FILTER_OPTIONS_URL, {'category': cosmetics.id})

    assert response.status_code == 200
    assert _tag_names(response) == {'Foundation'}


@pytest.mark.django_db
def test_subcategory_view_shows_only_tags_assigned_to_it(
    client, cosmetics, makeup, global_tag
):
    foundation = ProductTag.objects.create(name='Foundation')
    foundation.subcategories.add(makeup)
    ProductTag.objects.create(name='Lipstick')

    response = client.get(
        FILTER_OPTIONS_URL,
        {'category': cosmetics.id, 'subcategory': makeup.id},
    )

    assert response.status_code == 200
    assert _tag_names(response) == {'Foundation'}


@pytest.mark.django_db
def test_group_linked_to_category_is_included(client, cosmetics, global_tag):
    group = TagGroup.objects.create(name='Skin Type')
    group.categories.add(cosmetics)
    ProductTag.objects.create(name='Oily', group=group)

    response = client.get(FILTER_OPTIONS_URL, {'category': cosmetics.id})

    assert response.status_code == 200
    assert _tag_names(response) == {'Oily'}


@pytest.mark.django_db
def test_tag_counts_are_scoped_to_the_category(
    client, cosmetics, hardware, makeup, scissors
):
    foundation = ProductTag.objects.create(name='Foundation')
    foundation.subcategories.add(makeup)
    kitchen_scissor = ProductTag.objects.create(name='Kitchen Scissor')
    kitchen_scissor.subcategories.add(scissors)

    product = Product.objects.create(
        name='Liquid Foundation',
        sku='FND-001',
        description='Matte finish.',
        category=cosmetics,
        subcategory=makeup,
        base_price='199.00',
        is_active=True,
    )
    # Product.tags is the M2M the filter_options counts read from.
    product.tags.add(foundation)

    response = client.get(FILTER_OPTIONS_URL, {'category': cosmetics.id})

    assert response.status_code == 200
    tags = {
        tag['name']: tag['count']
        for group in response.json()['tag_groups']
        for tag in group['tags']
    }
    assert tags == {'Foundation': 1}