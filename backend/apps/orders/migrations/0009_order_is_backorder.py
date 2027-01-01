# Adds Order.is_backorder so a made-to-order (stock-0) order can be told apart
# from a normal one, and the storefront can show the 7-day lead time.
#
# Idempotent: the column is added only when missing.

from django.db import migrations, models


def add_is_backorder(apps, schema_editor):
    table = 'orders_order'
    connection = schema_editor.connection

    with connection.cursor() as cursor:
        existing = {
            c.name for c in
            connection.introspection.get_table_description(cursor, table)
        }

    if 'is_backorder' not in existing:
        schema_editor.execute(
            f'ALTER TABLE {table} ADD COLUMN "is_backorder" boolean NOT NULL DEFAULT false'
        )

    item_table = 'orders_orderitem'
    with connection.cursor() as cursor:
        item_existing = {
            c.name for c in
            connection.introspection.get_table_description(cursor, item_table)
        }
    if 'is_backorder' not in item_existing:
        schema_editor.execute(
            f'ALTER TABLE {item_table} ADD COLUMN "is_backorder" boolean NOT NULL DEFAULT false'
        )


class Migration(migrations.Migration):

    dependencies = [
        ('orders', '0008_order_tax_snapshot_and_payment_ledger'),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunPython(add_is_backorder, migrations.RunPython.noop),
            ],
            state_operations=[
                migrations.AddField(
                    model_name='order',
                    name='is_backorder',
                    field=models.BooleanField(
                        default=False,
                        help_text='True when at least one line exceeded available stock and must be made to order',
                    ),
                ),
                migrations.AddField(
                    model_name='orderitem',
                    name='is_backorder',
                    field=models.BooleanField(
                        default=False,
                        help_text='True when this line exceeded available stock and is made to order',
                    ),
                ),
            ],
        ),
    ]
