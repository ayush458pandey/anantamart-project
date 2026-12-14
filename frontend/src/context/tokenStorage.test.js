import test from 'node:test';
import assert from 'node:assert/strict';

import {
  getAccessToken,
  setAccessToken,
  clearAccessToken,
  purgeLegacyTokens,
  STORAGE_KEYS,
  LEGACY_TOKEN_KEYS,
} from './tokenStorage.js';

test('the access token is held in memory, not in storage', () => {
  clearAccessToken();
  assert.equal(getAccessToken(), null);

  setAccessToken('abc.def.ghi');
  assert.equal(getAccessToken(), 'abc.def.ghi');

  clearAccessToken();
  assert.equal(getAccessToken(), null);
});

test('setting a falsy token clears it', () => {
  setAccessToken('abc');
  setAccessToken(undefined);
  assert.equal(getAccessToken(), null);
});

test('the refresh token is never a storage key', () => {
  // The refresh token is an HttpOnly cookie; if it ever appears here, an XSS
  // bug becomes full account takeover.
  const keys = Object.values(STORAGE_KEYS);
  assert.equal(keys.includes('refresh_token'), false);
  assert.equal(keys.includes('access_token'), false);
});

test('purgeLegacyTokens removes tokens written by older builds', () => {
  const removed = [];
  const result = purgeLegacyTokens((key) => removed.push(key));

  assert.equal(result, true);
  assert.deepEqual(removed.sort(), [...LEGACY_TOKEN_KEYS].sort());
});

test('purgeLegacyTokens tolerates a missing removeItem', () => {
  assert.equal(purgeLegacyTokens(undefined), false);
});
