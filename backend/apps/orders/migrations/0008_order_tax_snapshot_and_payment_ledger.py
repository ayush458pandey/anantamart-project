# Adds the buyer tax snapshot, IGST, sequential invoice number and the
# verified-payment ledger, and switches OrderItem.product to SET_NULL so
# deleting a product no longer erases historical order lines.
#
# Idempotent and additive: each column is added only when missing, and the
# product FK is altered only when it still cascades.

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


NEW_ORDER_COLUMNS = {
    'igst': 'numeric(10, 2) NOT NULL DEFAULT 0',
    'buyer_gstin': "varchar(15) NOT NULL DEFAULT ''",
    'buyer_business_name': "varchar(200) NOT NULL DEFAULT ''",
    'place_of_supply': "varchar(100) NOT NULL DEFAULT ''",
    'invoice_number': 'varchar(50) NULL',
}


def add_order_columns(apps, schema_editor):
    table = 'orders_order'
    connection = schema_editor.connection

    with connection.cursor() as cursor:
        existing = {
            c.name for c in
            connection.introspection.get_table_description(cursor, table)
        }

    for column, definition in NEW_ORDER_COLUMNS.items():
        if column not in existing:
            schema_editor.execute(
                f'ALTER TABLE {table} ADD COLUMN "{column}" {definition}'
            )

    with connection.cursor() as cursor:
        constraints = connection.introspection.get_constraints(cursor, table)
    if not any(
        c.get('unique') and c.get('columns') == ['invoice_number']
        for c in constraints.values()
    ):
        schema_editor.execute(
            f'ALTER TABLE {table} ADD CONSTRAINT orders_order_invoice_number_key '
            'UNIQUE (invoice_number)'
        )


def alter_orderitem_product_fk(apps, schema_editor):
    """Switch OrderItem.product from CASCADE to SET_NULL."""
    table = 'orders_orderitem'
    connection = schema_editor.connection

    with connection.cursor() as cursor:
        constraints = connection.introspection.get_constraints(cursor, table)

    fk_name = None
    for name, info in constraints.items():
        if info.get('foreign_key') and info.get('columns') == ['product_id']:
            fk_name = name
            break

    if fk_name:
        schema_editor.execute(f'ALTER TABLE {table} DROP CONSTRAINT "{fk_name}"')

    schema_editor.execute(
        f'ALTER TABLE {table} ALTER COLUMN product_id DROP NOT NULL'
    )
    schema_editor.execute(
        f'ALTER TABLE {table} ADD CONSTRAINT orders_orderitem_product_id_fk '
        'FOREIGN KEY (product_id) REFERENCES products_product (id) '
        'DEFERRABLE INITIALLY DEFERRED'
    )


class Migration(migrations.Migration):

    dependencies = [
        ('orders', '0007_orderitem_gst_snapshots'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunPython(add_order_columns, migrations.RunPython.noop),
                migrations.RunPython(alter_orderitem_product_fk, migrations.RunPython.noop),
            ],
            state_operations=[
                migrations.AddField(
                    model_name='order',
                    name='igst',
                    field=models.DecimalField(
                        decimal_places=2, default=0, max_digits=10,
                        help_text='Integrated GST for inter-state sales (seller is in West Bengal)',
                    ),
                ),
                migrations.AddField(
                    model_name='order',
                    name='buyer_gstin',
                    field=models.CharField(
                        blank=True, default='', max_length=15,
                        help_text='Buyer GSTIN at time of purchase',
                    ),
                ),
                migrations.AddField(
                    model_name='order',
                    name='buyer_business_name',
                    field=models.CharField(
                        blank=True, default='', max_length=200,
                        help_text='Buyer business name at time of purchase',
                    ),
                ),
                migrations.AddField(
                    model_name='order',
                    name='place_of_supply',
                    field=models.CharField(
                        blank=True, default='', max_length=100,
                        help_text='State of supply used to decide CGST+SGST vs IGST',
                    ),
                ),
                migrations.AddField(
                    model_name='order',
                    name='invoice_number',
                    field=models.CharField(
                        blank=True, max_length=50, null=True, unique=True,
                        help_text='Sequential tax-invoice number, separate from order_number',
                    ),
                ),
                migrations.AlterField(
                    model_name='order',
                    name='payment_method',
                    field=models.CharField(
                        choices=[
                            ('credit-terms', 'Credit Terms'),
                            ('upi', 'UPI Payment'),
                            ('card', 'Credit/Debit Card'),
                            ('netbanking', 'Net Banking'),
                            ('lc', 'Letter of Credit'),
                            ('advance', 'Advance Payment'),
                            ('qr-scan', 'Scan & Pay (UPI QR)'),
                        ],
                        max_length=50,
                    ),
                ),
                migrations.AlterField(
                    model_name='orderitem',
                    name='product',
                    field=models.ForeignKey(
                        blank=True, null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        to='products.product',
                    ),
                ),
                migrations.CreateModel(
                    name='InvoiceSequence',
                    fields=[
                        ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                        ('financial_year', models.CharField(max_length=10, unique=True)),
                        ('last_number', models.PositiveIntegerField(default=0)),
                    ],
                ),
                migrations.CreateModel(
                    name='PaymentVerification',
                    fields=[
                        ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                        ('razorpay_order_id', models.CharField(db_index=True, max_length=100)),
                        ('razorpay_payment_id', models.CharField(max_length=100, unique=True)),
                        ('amount', models.DecimalField(decimal_places=2, default=0, max_digits=10)),
                        ('verified_at', models.DateTimeField(auto_now_add=True)),
                        ('consumed_at', models.DateTimeField(blank=True, null=True)),
                        ('user', models.ForeignKey(
                            on_delete=django.db.models.deletion.CASCADE,
                            related_name='payment_verifications',
                            to=settings.AUTH_USER_MODEL,
                        )),
                    ],
                    options={'ordering': ['-verified_at']},
                ),
            ],
        ),
    ]
