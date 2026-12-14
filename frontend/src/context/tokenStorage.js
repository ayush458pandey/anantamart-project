/**
 * Where the session lives.
 *
 * The refresh token is NOT here: the server sets it as an HttpOnly cookie, so
 * page scripts (including any injected by an XSS bug) cannot read it. Only the
 * short-lived access token and a non-authoritative user cache are kept, and the
 * access token is held in memory so it disappears when the tab closes.
 *
 * Kept free of React and of `localStorage` globals so the behaviour can be
 * unit-tested with an injected storage.
 */

export const STORAGE_KEYS = {
  user: 'user',
};

/** Keys written by older builds. Cleared on sight so they stop being a target. */
export const LEGACY_TOKEN_KEYS = ['access_token', 'refresh_token'];

// Module-level, so it is gone after a reload. A reload re-authenticates with
// the HttpOnly refresh cookie.
let accessToken = null;

export function getAccessToken() {
  return accessToken;
}

export function setAccessToken(token) {
  accessToken = token || null;
}

export function clearAccessToken() {
  accessToken = null;
}

/**
 * Remove tokens left behind by a previous build.
 * @param {(key: string) => void} removeItem
 * @returns {boolean} true when something was actually removed
 */
export function purgeLegacyTokens(removeItem) {
  let removed = false;
  for (const key of LEGACY_TOKEN_KEYS) {
    if (typeof removeItem !== 'function') break;
    removeItem(key);
    removed = true;
  }
  return removed;
}
