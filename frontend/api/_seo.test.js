import test from 'node:test';
import assert from 'node:assert/strict';

import {
  buildProductHead,
  buildFallbackHead,
  buildDescription,
  buildTitle,
  buildProductJsonLd,
  truncate,
  escapeHtml,
  serializeJsonLd,
  SITE_URL,
} from './_seo.js';

const product = {
  name: '70mm Cloth Cutting Machine',
  slug: '70mm-cloth-cutting-machine',
  sku: 'CUT-70',
  description: 'A compact cloth cutting machine for tailoring shops and boutiques.',
  brand_name: 'Lejiang',
  category_name: 'Sewing Machine Parts',
  base_price: '3500.00',
  stock_status: 'in-stock',
  images: [
    { image_url: 'https://res.cloudinary.com/demo/image/upload/a.jpg', is_primary: false },
    { image_url: 'https://res.cloudinary.com/demo/image/upload/b.jpg', is_primary: true },
  ],
};

test('the canonical URL is the product page, not the homepage', () => {
  // The regression: every page declared itself a duplicate of "/".
  const head = buildProductHead(product, product.slug);

  assert.equal(head.canonicalUrl, `${SITE_URL}/product/70mm-cloth-cutting-machine`);
  assert.match(head.html, /<link rel="canonical" href="https:\/\/ananta-mart\.in\/product\/70mm-cloth-cutting-machine" \/>/);
});

test('the title is unique per product', () => {
  const head = buildProductHead(product, product.slug);

  assert.match(head.title, /70mm Cloth Cutting Machine/);
  assert.match(head.title, /Ananta Mart/);
});

test('the description comes from the product when it is substantial', () => {
  const head = buildProductHead(product, product.slug);

  assert.match(head.description, /compact cloth cutting machine/);
});

test('a thin description falls back to a composed one', () => {
  // Real rows carry placeholder text as short as one character.
  const thin = { ...product, description: 'x' };
  const description = buildDescription(thin);

  assert.match(description, /70mm Cloth Cutting Machine/);
  assert.match(description, /Lejiang/);
  assert.match(description, /Sewing Machine Parts/);
});

test('the primary image is preferred for og:image', () => {
  const head = buildProductHead(product, product.slug);

  assert.equal(head.image, 'https://res.cloudinary.com/demo/image/upload/b.jpg');
  assert.match(head.html, /property="og:image" content="https:\/\/res\.cloudinary\.com\/demo\/image\/upload\/b\.jpg"/);
});

test('a product with no image falls back to the default card', () => {
  const head = buildProductHead({ ...product, images: [] }, product.slug);

  assert.match(head.image, /og-default\.png$/);
});

test('Product JSON-LD carries price, currency and availability', () => {
  const jsonLd = buildProductJsonLd(product, `${SITE_URL}/product/${product.slug}`);

  assert.equal(jsonLd['@type'], 'Product');
  assert.equal(jsonLd.name, product.name);
  assert.equal(jsonLd.sku, 'CUT-70');
  assert.equal(jsonLd.offers.price, '3500.00');
  assert.equal(jsonLd.offers.priceCurrency, 'INR');
  assert.equal(jsonLd.offers.availability, 'https://schema.org/InStock');
  assert.equal(jsonLd.brand.name, 'Lejiang');
});

test('an out-of-stock product is marked OutOfStock', () => {
  const jsonLd = buildProductJsonLd(
    { ...product, stock_status: 'out-of-stock' },
    `${SITE_URL}/product/${product.slug}`
  );

  assert.equal(jsonLd.offers.availability, 'https://schema.org/OutOfStock');
});

test('a product with no price omits the offers block', () => {
  const jsonLd = buildProductJsonLd(
    { ...product, base_price: null, mrp: null },
    `${SITE_URL}/product/${product.slug}`
  );

  assert.equal(jsonLd.offers, undefined);
});

test('the head includes both JSON-LD blocks', () => {
  const head = buildProductHead(product, product.slug);

  assert.equal(head.jsonLd.length, 2);
  assert.equal(head.jsonLd[0]['@type'], 'Product');
  assert.equal(head.jsonLd[1]['@type'], 'BreadcrumbList');
  assert.equal((head.html.match(/application\/ld\+json/g) || []).length, 2);
});

test('a product name containing a script tag cannot break out of JSON-LD', () => {
  const hostile = { ...product, name: 'Widget</script><script>alert(1)</script>' };
  const head = buildProductHead(hostile, 'widget');

  // The raw closing tag must not appear inside the JSON-LD script block.
  const jsonLdBlocks = head.html.match(
    /<script type="application\/ld\+json">([\s\S]*?)<\/script>/g
  );
  assert.ok(jsonLdBlocks.length > 0);
  for (const block of jsonLdBlocks) {
    assert.equal(block.includes('</script><script>'), false);
  }
});

test('HTML in a product name is escaped in the title and meta tags', () => {
  const hostile = { ...product, name: '<img src=x onerror=alert(1)>' };
  const head = buildProductHead(hostile, 'widget');

  assert.equal(head.html.includes('<img src=x'), false);
  assert.match(head.html, /&lt;img src=x/);
});

test('the fallback head has no product canonical', () => {
  const head = buildFallbackHead();

  assert.equal(head.canonicalUrl, `${SITE_URL}/`);
  assert.equal(head.jsonLd.length, 0);
});

test('truncate cuts on a word boundary and adds an ellipsis', () => {
  const long = 'word '.repeat(60);
  const result = truncate(long, 50);

  assert.ok(result.length <= 50);
  assert.ok(result.endsWith('…'));
  assert.equal(result.includes('  '), false);
});

test('truncate leaves short text untouched', () => {
  assert.equal(truncate('short text', 50), 'short text');
});

test('escapeHtml neutralises attribute-breaking characters', () => {
  assert.equal(escapeHtml('a"b<c>d&e'), 'a&quot;b&lt;c&gt;d&amp;e');
});

test('serializeJsonLd escapes angle brackets', () => {
  assert.equal(serializeJsonLd({ a: '</script>' }), '{"a":"\\u003c/script>"}');
});

test('buildTitle falls back when the product has no name', () => {
  assert.match(buildTitle({}), /Ananta Mart/);
});
