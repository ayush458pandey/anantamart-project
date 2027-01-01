/** Storefront contact details used for price enquiries. */
export const WHATSAPP_NUMBER = '916291467226';

/**
 * Builds a WhatsApp deep link that asks for the price of a product, including
 * its SKU and a link back to the product page so the reply can be matched.
 */
export function buildPriceEnquiryUrl(product) {
    const origin = typeof window !== 'undefined' ? window.location.origin : '';
    const url = origin ? `${origin}/product/${product.slug || product.id}` : '';
    const lines = [
        'Hi Ananta Mart, please share the price for:',
        product.name,
        product.sku ? `SKU: ${product.sku}` : null,
        url || null,
    ].filter(Boolean);
    return `https://wa.me/${WHATSAPP_NUMBER}?text=${encodeURIComponent(lines.join('\n'))}`;
}
