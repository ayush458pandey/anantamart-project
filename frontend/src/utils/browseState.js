/**
 * Remembers the catalogue browse state across a page reload.
 *
 * Selecting a category / subcategory / brand does not change the URL — the
 * state lives in React and history entries are pushed by hand. A refresh
 * therefore dropped the user back to the homepage root. Persisting the few
 * ids that define the current view keeps the reload where it was.
 *
 * Only ids and flags are stored: everything else is re-fetched from the API
 * on mount, so a stale entry can never render wrong data.
 */

export const BROWSE_STATE_KEY = 'anantamart:browse-state';

const EMPTY_STATE = {
    categoryId: null,
    subcategoryId: null,
    brandId: null,
    brandParam: null,
    showSubcategoryView: true,
    filterSubcategoryIds: [],
    tagIds: [],
    brandNames: [],
};

const asId = (value) => {
    if (value === null || value === undefined || value === '') return null;
    const numeric = Number(value);
    return Number.isFinite(numeric) ? numeric : value;
};

const asIdList = (values) => (Array.isArray(values)
    ? values.map(asId).filter(v => v !== null && v !== undefined)
    : []);

const asStringList = (values) => (Array.isArray(values)
    ? values.filter(v => typeof v === 'string' && v)
    : []);

/** Normalise an arbitrary blob into a safe browse state. */
export function normalizeBrowseState(raw) {
    if (!raw || typeof raw !== 'object') return { ...EMPTY_STATE };
    return {
        categoryId: asId(raw.categoryId),
        subcategoryId: asId(raw.subcategoryId),
        brandId: asId(raw.brandId),
        brandParam: typeof raw.brandParam === 'string' && raw.brandParam ? raw.brandParam : null,
        showSubcategoryView: raw.showSubcategoryView !== false,
        filterSubcategoryIds: asIdList(raw.filterSubcategoryIds),
        tagIds: asIdList(raw.tagIds),
        brandNames: asStringList(raw.brandNames),
    };
}

export function loadBrowseState(storage) {
    try {
        const raw = storage.getItem(BROWSE_STATE_KEY);
        if (!raw) return null;
        return normalizeBrowseState(JSON.parse(raw));
    } catch {
        // Corrupt or unavailable storage: fall back to a clean homepage.
        return null;
    }
}

export function saveBrowseState(storage, state) {
    try {
        storage.setItem(BROWSE_STATE_KEY, JSON.stringify(normalizeBrowseState(state)));
    } catch {
        // Storage full or blocked — losing the restore hint is harmless.
    }
}

export function clearBrowseState(storage) {
    try {
        storage.removeItem(BROWSE_STATE_KEY);
    } catch {
        // Ignore.
    }
}

/** Fired when something outside Home wants the catalogue back at the root. */
export const BROWSE_RESET_EVENT = 'anantamart:browse-reset';

/**
 * "Take me home": forget the saved browse state and tell any mounted
 * catalogue view to reset itself. Used by the logo, the search placeholder
 * and the bottom-nav Catalog tab.
 *
 * Without the in-page signal the logo click reloaded the same URL and the
 * restore logic put the user back in the subcategory they were trying to
 * leave.
 */
export function goHomeRoot(navigate) {
    clearBrowseState(typeof window !== 'undefined' ? window.sessionStorage : null);
    if (typeof window !== 'undefined') {
        window.dispatchEvent(new Event(BROWSE_RESET_EVENT));
    }
    if (navigate) navigate('/');
}

/** True when the state describes anything other than the homepage root. */
export function isFilteredBrowseState(state) {
    if (!state) return false;
    return Boolean(
        (state.categoryId !== null && state.categoryId !== 'all') ||
        state.subcategoryId !== null ||
        state.brandId !== null ||
        state.brandParam ||
        state.filterSubcategoryIds.length > 0 ||
        state.tagIds.length > 0 ||
        state.brandNames.length > 0 ||
        state.showSubcategoryView === false
    );
}

export const EMPTY_BROWSE_STATE = EMPTY_STATE;
