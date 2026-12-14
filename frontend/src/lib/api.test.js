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

test('saved kitchen events refresh only the affected household, without including private values', async () => {
  const previousWindow = globalThis.window, previousFetch = globalThis.fetch;
  const events = [];
  globalThis.window = { location: { origin: 'https://kitchen.test' }, dispatchEvent: (event) => events.push(event) };
  globalThis.fetch = async () => new Response(JSON.stringify({ status: 'ok', private_note: 'synthetic note' }), { status: 200 });
  try {
    await api('/households/7/meals/2030-01-05/dinner', { method: 'PUT', body: { guest_count: 8 } });
    await api('/households/7/pantry', { method: 'PUT', body: { quantity: '500' } });
    await api('/households/7/assistant/drafts/1/confirm', { method: 'POST', body: {} });
    await api('/households/7/weekly-plan/drafts/2/confirm', { method: 'POST', body: {} });
    assert.equal(events.length, 4);
    for (const event of events) {
      assert.equal(event.type, 'kitchen-data-saved');
      assert.deepEqual(event.detail, { householdId: 7 });
    }
    events.length = 0;
    await api('/households/7/groceries');
    await api('/households/7/meals/2030-01-05/dinner/ideas', { method: 'POST', body: {} });
    await api('/households/7/assistant/drafts', { method: 'POST', body: {} });
    await api('/households/7/assistant/drafts/1/discard', { method: 'POST', body: {} });
    await api('/households/7/weekly-plan/drafts', { method: 'POST', body: {} });
    await api('/households/7/weekly-plan/drafts/2', { method: 'PATCH', body: {} });
    await api('/households/7/weekly-plan/drafts/2/discard', { method: 'POST', body: {} });
    await api('/auth/logout', { method: 'POST', body: {} });
    assert.equal(events.length, 0);
    globalThis.fetch = async () => new Response(JSON.stringify({ detail: 'Conflict' }), { status: 409 });
    await assert.rejects(api('/households/7/pantry', { method: 'PUT', body: {} }));
    assert.equal(events.length, 0);
    globalThis.fetch = async () => new Response(null, { status: 204 });
    assert.equal(await api('/households/7/rules/9', { method: 'DELETE' }), null);
    assert.deepEqual(events[0].detail, { householdId: 7 });
  } finally { globalThis.window = previousWindow; globalThis.fetch = previousFetch; }
});
