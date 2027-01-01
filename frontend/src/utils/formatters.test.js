import test from 'node:test';
import assert from 'node:assert/strict';
import { formatMoq, formatPriceUnit } from './formatters.js';

test('a single-piece unit label is dropped from the MOQ', () => {
  // The default unit is "1 pack" — it adds nothing to the count.
  assert.equal(formatMoq(100, '1 pack'), '100');
  assert.equal(formatMoq(10, '1 pack'), '10');
  assert.equal(formatMoq(6, '1 pack'), '6');
});

test('a multi-piece pack reports the total pieces the minimum covers', () => {
  assert.equal(formatMoq(1, '12 pcs'), '12 pcs');
  assert.equal(formatMoq(2, '12 pcs'), '24 pcs');
  assert.equal(formatMoq(10, '10 pcs'), '100 pcs');
});

test('a bare unit label or missing unit falls back to the count', () => {
  assert.equal(formatMoq(100), '100');
  assert.equal(formatMoq(100, ''), '100');
  assert.equal(formatMoq(100, 'pcs'), '100');
});

test('a missing MOQ counts as one unit', () => {
  assert.equal(formatMoq(undefined, '1 pack'), '1');
  assert.equal(formatMoq(0, '1 pack'), '1');
});

// ---------------------------------------------------------------------------
// formatPriceUnit — the suffix shown next to a price ("/ pc", "/ doz", ...)
// ---------------------------------------------------------------------------

test('a single-piece unit becomes the piece noun', () => {
  assert.equal(formatPriceUnit('1 pack'), 'pack');
  assert.equal(formatPriceUnit('1 pc'), 'pc');
  assert.equal(formatPriceUnit('1 piece'), 'pc');
  assert.equal(formatPriceUnit('1 box'), 'box');
});

test('a multi-piece unit keeps its count so the price is unambiguous', () => {
  assert.equal(formatPriceUnit('12 pcs'), '12 pcs');
  assert.equal(formatPriceUnit('10 pcs'), '10 pcs');
  assert.equal(formatPriceUnit('12 pieces'), '12 pcs');
  assert.equal(formatPriceUnit('2 dozen'), '2 doz');
});

test('a bare unit noun is used as-is', () => {
  assert.equal(formatPriceUnit('dozen'), 'dozen');
  assert.equal(formatPriceUnit('box'), 'box');
  assert.equal(formatPriceUnit('PCS'), 'pcs');
});

test('an empty or missing unit yields no suffix', () => {
  assert.equal(formatPriceUnit(''), '');
  assert.equal(formatPriceUnit('   '), '');
  assert.equal(formatPriceUnit(null), '');
  assert.equal(formatPriceUnit(undefined), '');
  assert.equal(formatPriceUnit('12'), '');
});