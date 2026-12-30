"""Server-side order pricing.

The storefront used to send subtotal / discount / cgst / sgst / total in the
request body and the server stored them verbatim, so a crafted request could
buy anything for ₹1. Everything here is derived from the cart lines and the
product's own tax slab instead.
"""
from decimal import Decimal, ROUND_HALF_UP

SELLER_STATE = 'West Bengal'

DISCOUNT_THRESHOLD = Decimal('10000')
DISCOUNT_RATE = Decimal('0.10')
FREE_DELIVERY_THRESHOLD = Decimal('5000')

DELIVERY_CHARGES = {
    'express': Decimal('150'),
    'standard': Decimal('50'),
    'scheduled': Decimal('0'),
}

# The storefront sends the display name ("Express Delivery"); older clients
# send the id. Accept both.
DELIVERY_ALIASES = {
    'express': 'express',
    'express delivery': 'express',
    'standard': 'standard',
    'standard delivery': 'standard',
    'scheduled': 'scheduled',
    'scheduled delivery': 'scheduled',
}

TWO_PLACES = Decimal('0.01')


def _money(value):
    return Decimal(value).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def resolve_delivery_option(value):
    """Map a delivery id or display name to its canonical id."""
    key = (value or '').strip().lower()
    return DELIVERY_ALIASES.get(key, 'standard')


def normalize_state(value):
    return (value or '').strip().lower()


def is_inter_state(buyer_state):
    """True when the buyer is outside the seller's state (IGST applies)."""
    state = normalize_state(buyer_state)
    if not state:
        return False
    return state != normalize_state(SELLER_STATE)


def compute_totals(lines, delivery_option='standard', buyer_state=''):
    """Compute the full price breakdown for a set of order lines.

    Args:
        lines: iterable of dicts with ``unit_price``, ``quantity`` and
            ``tax_rate`` (GST %). Prices are GST-inclusive, matching the
            storefront.
        delivery_option: delivery id or display name.
        buyer_state: state of the delivery address, used to pick CGST+SGST
            (intra-state) or IGST (inter-state).

    Returns:
        dict with subtotal, discount, cgst, sgst, igst, delivery_charges,
        total, delivery_option and place_of_supply.
    """
    lines = list(lines)
    subtotal = sum(
        (Decimal(str(line['unit_price'])) * int(line['quantity']) for line in lines),
        Decimal('0'),
    )
    subtotal = _money(subtotal)

    discount = _money(subtotal * DISCOUNT_RATE) if subtotal > DISCOUNT_THRESHOLD else Decimal('0.00')

    option = resolve_delivery_option(delivery_option)
    delivery = Decimal('0.00') if subtotal > FREE_DELIVERY_THRESHOLD else DELIVERY_CHARGES[option]

    total = _money(subtotal - discount + delivery)

    # Back-calculate the GST already included in the line prices.
    discount_ratio = (discount / subtotal) if subtotal > 0 else Decimal('0')
    tax_total = Decimal('0')
    for line in lines:
        line_total = Decimal(str(line['unit_price'])) * int(line['quantity'])
        taxable_inclusive = line_total * (Decimal('1') - discount_ratio)
        rate = Decimal(str(line.get('tax_rate') or 0))
        if rate > 0:
            tax_total += taxable_inclusive * rate / (Decimal('100') + rate)
    tax_total = _money(tax_total)

    if is_inter_state(buyer_state):
        cgst = Decimal('0.00')
        sgst = Decimal('0.00')
        igst = tax_total
    else:
        cgst = _money(tax_total / 2)
        sgst = _money(tax_total - cgst)
        igst = Decimal('0.00')

    return {
        'subtotal': subtotal,
        'discount': discount,
        'cgst': cgst,
        'sgst': sgst,
        'igst': igst,
        'delivery_charges': _money(delivery),
        'total': total,
        'delivery_option': option,
        'place_of_supply': (buyer_state or '').strip() or SELLER_STATE,
    }
