# Adds Product.price_on_request so a product can hide its price on the
# storefront and show "Ask for Price" instead.
#
# Idempotent: the column is added only when missing.

from django.db import migrations, models


def add_price_on_request(apps, schema_editor):
    table = 'products_product'
    connection = schema_editor.connection

    with connection.cursor() as cursor:
        existing = {
            c.name for c in
            connection.introspection.get_table_description(cursor, table)
        }

    if 'price_on_request' not in existing:
        schema_editor.execute(
            f'ALTER TABLE {table} ADD COLUMN "price_on_request" boolean NOT NULL DEFAULT false'
        )


class Migration(migrations.Migration):

    dependencies = [
        ('products', '0024_backfill_stock_status'),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunPython(add_price_on_request, migrations.RunPython.noop),
            ],
            state_operations=[
                migrations.AddField(
                    model_name='product',
                    name='price_on_request',
                    field=models.BooleanField(
                        default=False,
                        help_text="Hide the price on the storefront and show 'Ask for Price' instead",
                    ),
                ),
            ],
        ),
    ]
