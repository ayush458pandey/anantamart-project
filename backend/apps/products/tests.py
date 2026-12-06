from django.urls import reverse
from rest_framework.test import APITestCase

from .models import Brand, Category, Product


class ProductVisibilityTests(APITestCase):
    def test_list_hides_products_from_inactive_brands_but_keeps_unbranded(self):
        category = Category.objects.create(name='Test category')
        active_brand = Brand.objects.create(name='Active brand')
        inactive_brand = Brand.objects.create(name='Inactive brand', is_active=False)
        active_product = Product.objects.create(
            name='Active branded product',
            sku='ACTIVE-BRAND-1',
            category=category,
            description='Visible product',
            brand_ref=active_brand,
            brand=active_brand.name,
            base_price=10,
        )
        inactive_brand_product = Product.objects.create(
            name='Inactive branded product',
            sku='INACTIVE-BRAND-1',
            category=category,
            description='Hidden product',
            brand_ref=inactive_brand,
            brand=inactive_brand.name,
            base_price=10,
        )
        unbranded_product = Product.objects.create(
            name='Unbranded product',
            sku='UNBRANDED-1',
            category=category,
            description='Visible unbranded product',
            base_price=10,
        )

        response = self.client.get(reverse('product-list'))

        self.assertEqual(response.status_code, 200)
        results = response.data.get('results', response.data)
        product_names = {product['name'] for product in results}
        self.assertIn(active_product.name, product_names)
        self.assertIn(unbranded_product.name, product_names)
        self.assertNotIn(inactive_brand_product.name, product_names)