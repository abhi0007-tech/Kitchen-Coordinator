import assert from 'node:assert/strict';
import test from 'node:test';
import { watchMemberships } from './membershipWatcher.js';

function setup(apiCall) {
  const browser = new EventTarget();
  browser.document = new EventTarget(); browser.document.visibilityState = 'visible';
  browser.setInterval = (callback) => { browser.tick = callback; return 1; };
  browser.clearInterval = () => { browser.cleared = true; };
  const updates = [], expired = [], revoked = [];
  const watcher = watchMemberships({ userId: 10, apiCall, browser,
    onUpdate: (user) => updates.push(user), onExpired: () => expired.push(true), onRevoked: (id) => revoked.push(id) });
  return { browser, updates, expired, revoked, watcher };
}
const flush = () => new Promise((resolve) => setImmediate(resolve));

test('focus, visible-tab return and polling refresh current memberships', async () => {
  let calls = 0;
  const k = setup(async () => { calls++; return { id: 10, households: [{ id: 2 }] }; });
  k.browser.dispatchEvent(new Event('focus')); await flush();
  k.browser.document.visibilityState = 'hidden';
  await k.browser.tick(); assert.equal(calls, 1);
  k.browser.document.visibilityState = 'visible';
  k.browser.document.dispatchEvent(new Event('visibilitychange')); await flush();
  await k.browser.tick();
  assert.equal(calls, 3); assert.equal(k.updates.length, 3);
  k.watcher.stop();
  k.browser.dispatchEvent(new Event('focus')); await flush();
  assert.equal(calls, 3); assert(k.browser.cleared);
});

test('an ended assignment invalidates a pending old membership response', async () => {
  const pending = [];
  const k = setup(() => new Promise((resolve) => pending.push(resolve)));
  const first = k.watcher.refresh();
  k.browser.dispatchEvent(new CustomEvent('household-access-lost', { detail: { householdId: 1 } }));
  assert.deepEqual(k.revoked, [1]);
  pending[0]({ id: 10, households: [{ id: 1 }, { id: 2 }] }); await first;
  assert.equal(k.updates.length, 0);
  pending[1]({ id: 10, households: [{ id: 2 }] }); await flush();
  assert.deepEqual(k.updates[0].households, [{ id: 2 }]);
  k.watcher.stop();
});

test('expired or replaced identities clear the old session; outages do not imply revocation', async () => {
  for (const apiCall of [async () => { throw { status: 401 }; }, async () => ({ id: 99 })]) {
    const k = setup(apiCall); await k.watcher.refresh();
    assert.equal(k.expired.length, 1); assert.equal(k.updates.length, 0); k.watcher.stop();
  }
  const k = setup(async () => { throw { status: 503 }; }); await k.watcher.refresh();
  assert.equal(k.expired.length, 0); assert.equal(k.revoked.length, 0); k.watcher.stop();
});

test('unmounted views ignore pending membership responses', async () => {
  let resolve;
  const k = setup(() => new Promise((done) => { resolve = done; }));
  const pending = k.watcher.refresh(); k.watcher.stop();
  resolve({ id: 10, households: [{ id: 1 }] }); await pending;
  assert.equal(k.updates.length, 0);
});
