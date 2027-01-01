"""The catalogue list must not fire a query per product.

``extra_subcategories`` is prefetched, but reading it with ``.values_list()``
bypasses the prefetch cache and re-queries for every row, which pushed the
list endpoint past the 30s client timeout.
"""
from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from apps.products.models import Category, Product, Subcategory


@pytest.fixture
def many_products(db):
    category = Category.objects.create(name='Cosmetics')
    eye_care = Subcategory.objects.create(name='Eye Care', category=category)
    traditional = Subcategory.objects.create(name='Traditional Beauty', category=category)
    products = []
    for i in range(12):
        product = Product.objects.create(
            name=f'Product {i}',
            sku=f'SKU-{i}',
            description='desc',
            category=category,
            subcategory=eye_care,
            base_price=Decimal('100.00'),
            stock=5,
            moq=1,
            case_size=1,
            is_active=True,
        )
        product.extra_subcategories.add(traditional)
        products.append(product)
    return products


def test_list_query_count_does_not_grow_with_product_count(many_products):
    client = APIClient()
    with CaptureQueriesContext(connection) as ctx:
        response = client.get('/api/products/')
    assert response.status_code == 200

    # Query count must be bounded (a handful of prefetches), not ~1 per product.
    assert len(ctx) < len(many_products), (
        f"{len(ctx)} queries for {len(many_products)} products — prefetch is bypassed"
    )
