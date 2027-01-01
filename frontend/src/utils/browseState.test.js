import test from 'node:test';
import assert from 'node:assert/strict';

import {
    BROWSE_STATE_KEY,
    EMPTY_BROWSE_STATE,
    loadBrowseState,
    saveBrowseState,
    clearBrowseState,
    normalizeBrowseState,
    isFilteredBrowseState,
} from './browseState.js';

function makeStorage(initial = {}) {
    const data = new Map(Object.entries(initial));
    return {
        getItem: (k) => (data.has(k) ? data.get(k) : null),
        setItem: (k, v) => data.set(k, v),
        removeItem: (k) => data.delete(k),
    };
}

test('round-trips a category and subcategory across a reload', () => {
    const storage = makeStorage();
    saveBrowseState(storage, {
        categoryId: 2,
        subcategoryId: 5,
        brandId: null,
        brandParam: null,
        showSubcategoryView: false,
        filterSubcategoryIds: [],
        tagIds: [],
        brandNames: [],
    });

    const restored = loadBrowseState(storage);
    assert.equal(restored.categoryId, 2);
    assert.equal(restored.subcategoryId, 5);
    assert.equal(restored.showSubcategoryView, false);
});

test('round-trips filters and brands', () => {
    const storage = makeStorage();
    saveBrowseState(storage, {
        categoryId: 2,
        subcategoryId: null,
        brandId: 9,
        brandParam: null,
        showSubcategoryView: false,
        filterSubcategoryIds: [3, 4],
        tagIds: [11],
        brandNames: ['Neckline'],
    });

    const restored = loadBrowseState(storage);
    assert.deepEqual(restored.filterSubcategoryIds, [3, 4]);
    assert.deepEqual(restored.tagIds, [11]);
    assert.deepEqual(restored.brandNames, ['Neckline']);
    assert.equal(restored.brandId, 9);
});

test('returns null when nothing was saved', () => {
    assert.equal(loadBrowseState(makeStorage()), null);
});

test('ignores a corrupt saved blob instead of throwing', () => {
    const storage = makeStorage({ [BROWSE_STATE_KEY]: '{not json' });
    assert.equal(loadBrowseState(storage), null);
});

test('coerces string ids to numbers so lookups still match', () => {
    const state = normalizeBrowseState({ categoryId: '2', subcategoryId: '5' });
    assert.equal(state.categoryId, 2);
    assert.equal(state.subcategoryId, 5);
});

test('drops junk from the restored state', () => {
    const state = normalizeBrowseState({
        categoryId: '',
        subcategoryId: undefined,
        filterSubcategoryIds: ['3', null, 'x'],
        tagIds: 'not-a-list',
        brandNames: ['Ok', 42, ''],
        showSubcategoryView: 'nope',
    });
    assert.equal(state.categoryId, null);
    assert.equal(state.subcategoryId, null);
    assert.deepEqual(state.filterSubcategoryIds, [3, 'x']);
    assert.deepEqual(state.tagIds, []);
    assert.deepEqual(state.brandNames, ['Ok']);
    assert.equal(state.showSubcategoryView, true);
});

test('an untouched homepage counts as unfiltered', () => {
    assert.equal(isFilteredBrowseState({ ...EMPTY_BROWSE_STATE }), false);
    assert.equal(isFilteredBrowseState(null), false);
});

test('any selected category, subcategory or filter counts as filtered', () => {
    assert.equal(isFilteredBrowseState({ ...EMPTY_BROWSE_STATE, categoryId: 2 }), true);
    assert.equal(isFilteredBrowseState({ ...EMPTY_BROWSE_STATE, subcategoryId: 5 }), true);
    assert.equal(isFilteredBrowseState({ ...EMPTY_BROWSE_STATE, brandId: 1 }), true);
    assert.equal(isFilteredBrowseState({ ...EMPTY_BROWSE_STATE, tagIds: [3] }), true);
    assert.equal(isFilteredBrowseState({ ...EMPTY_BROWSE_STATE, showSubcategoryView: false }), true);
});

test('clear removes the stored state', () => {
    const storage = makeStorage();
    saveBrowseState(storage, { ...EMPTY_BROWSE_STATE, categoryId: 2 });
    clearBrowseState(storage);
    assert.equal(loadBrowseState(storage), null);
});
