import test from 'node:test';
import assert from 'node:assert/strict';
import { ASK_PRICE_LABEL, isPriceOnRequest } from './priceUtils.js';
import { buildPriceEnquiryUrl } from './contact.js';

test('flags a product whose price is hidden from the storefront', () => {
    assert.equal(isPriceOnRequest({ price_on_request: true }), true);
    assert.equal(isPriceOnRequest({ price_on_request: false }), false);
    assert.equal(isPriceOnRequest({}), false);
    assert.equal(isPriceOnRequest(null), false);
});

test('exposes a single label for the ask-for-price state', () => {
    assert.equal(ASK_PRICE_LABEL, 'Ask for Price');
});

test('enquiry link carries the product name, SKU and page URL', () => {
    globalThis.window = { location: { origin: 'https://ananta-mart.in' } };
    const url = buildPriceEnquiryUrl({ id: 7, name: 'Steel Bottle', sku: 'SB-01', slug: 'steel-bottle' });
    assert.match(url, /^https:\/\/wa\.me\/916291467226\?text=/);
    const text = decodeURIComponent(url.split('text=')[1]);
    assert.match(text, /Steel Bottle/);
    assert.match(text, /SKU: SB-01/);
    assert.match(text, /https:\/\/ananta-mart\.in\/product\/steel-bottle/);
    delete globalThis.window;
});

test('enquiry link falls back to the id when there is no slug', () => {
    globalThis.window = { location: { origin: 'https://ananta-mart.in' } };
    const url = buildPriceEnquiryUrl({ id: 42, name: 'Plain Box' });
    const text = decodeURIComponent(url.split('text=')[1]);
    assert.match(text, /\/product\/42/);
    assert.doesNotMatch(text, /SKU:/);
    delete globalThis.window;
});
