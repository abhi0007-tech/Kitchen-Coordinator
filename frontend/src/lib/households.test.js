import assert from 'node:assert/strict';
import test from 'node:test';
import { initialHouseholdId, readHouseholdSelection, rememberHousehold } from './households.js';

const user = { id: 10, households: [{ id: 1, role: 'cook' }, { id: 2, role: 'cook' }] };

test('a cook with two households explicitly chooses, and a valid choice survives refresh', () => {
  assert.equal(initialHouseholdId(user, null), null);
  assert.equal(initialHouseholdId(user, '2'), 2);
  assert.equal(initialHouseholdId({ ...user, households: [user.households[0]] }, null), 1);
});

test('revoked, foreign or explicitly cleared choices never switch to another household', () => {
  const remaining = { ...user, households: [user.households[1]] };
  for (const stored of ['1', '999', 'none']) assert.equal(initialHouseholdId(remaining, stored), null);
  assert.equal(initialHouseholdId({ id: 10, households: [] }, '1'), null);
});

test('household members keep the established initial selection behavior', () => {
  assert.equal(initialHouseholdId({ id: 10, households: [{ id: 1, role: 'household' }, { id: 2, role: 'household' }] }, null), 1);
});

test('stored selection is per identity and an empty choice persists', () => {
  const previous = globalThis.window;
  const values = new Map();
  globalThis.window = { sessionStorage: { getItem: (key) => values.get(key) ?? null, setItem: (key, value) => values.set(key, value) } };
  try {
    rememberHousehold(10, 2);
    assert.equal(readHouseholdSelection(10), '2');
    assert.equal(readHouseholdSelection(11), null);
    rememberHousehold(10, null);
    assert.equal(initialHouseholdId(user, readHouseholdSelection(10)), null);
  } finally { globalThis.window = previous; }
});
