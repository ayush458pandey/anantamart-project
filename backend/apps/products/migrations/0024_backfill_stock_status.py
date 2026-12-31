# Backfills `stock_status` from `stock` for every product and variant.
#
# `stock_status` is now derived in save(), but rows written before that (bulk
# updates, imports, admin actions) can still say "in-stock" while stock is 0.
# The storefront reads the status badge from this column, so a drifted row
# showed "In Stock" on a sold-out product and the ADD button fired a request
# the server rejected with 400.
#
# Idempotent: only rows whose status disagrees with stock are touched.

from django.db import migrations


def backfill_stock_status(apps, schema_editor):
    Product = apps.get_model('products', 'Product')
    ProductVariant = apps.get_model('products', 'ProductVariant')

    for model in (Product, ProductVariant):
        model.objects.filter(stock=0).exclude(
            stock_status='out-of-stock'
        ).update(stock_status='out-of-stock')
        model.objects.filter(stock__gt=0, stock__lte=5).exclude(
            stock_status='low-stock'
        ).update(stock_status='low-stock')
        model.objects.filter(stock__gt=5).exclude(
            stock_status='in-stock'
        ).update(stock_status='in-stock')


class Migration(migrations.Migration):

    dependencies = [
        ('products', '0023_product_draft_status_and_more'),
    ]

    operations = [
        migrations.RunPython(backfill_stock_status, migrations.RunPython.noop),
    ]
