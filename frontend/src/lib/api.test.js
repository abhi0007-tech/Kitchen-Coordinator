import assert from 'node:assert/strict';
import test from 'node:test';
import { api } from './api.js';

for (const lost of [true, false]) {
  test(lost ? 'revoked household response clears its context through an access-lost event' : 'missing records do not clear a valid household selection', async () => {
    const previousWindow = globalThis.window, previousFetch = globalThis.fetch;
    const events = [];
    globalThis.window = { location: { origin: 'https://kitchen.test' }, dispatchEvent: (event) => events.push(event) };
    globalThis.fetch = async () => new Response(JSON.stringify({ detail: 'Household not found.' }), {
      status: 404, headers: lost ? { 'X-Household-Access': 'unavailable' } : {},
    });
    try {
      await assert.rejects(api('/households/2/pantry'), (error) => error.status === 404);
      assert.equal(events.length, lost ? 1 : 0);
      if (lost) {
        assert.equal(events[0].type, 'household-access-lost');
        assert.deepEqual(events[0].detail, { householdId: 2 });
      }
    } finally { globalThis.window = previousWindow; globalThis.fetch = previousFetch; }
  });
}
