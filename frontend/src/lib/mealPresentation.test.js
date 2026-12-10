import assert from 'node:assert/strict';
import test from 'node:test';
import { mealPresentation } from './mealPresentation.js';

const meal = { skipped: false, portions: 12, guest_count: 8, usual_diners: [{ id: 1 }, { id: 2 }, { id: 3 }, { id: 4 }], absent_diner_ids: [], menu: [{ name: 'Dal tadka' }, { name: 'Jeera rice' }], dietary_rule: 'Vegetarian', dietary_tags: ['vegetarian'], applicable_rules: [], completed_at: null };
test('dish titles and guest breakdown use the confirmed total without adding guests twice', () => {
  const view = mealPresentation(meal);
  assert.equal(view.title, 'Dal tadka and Jeera rice');
  assert.equal(view.breakdown, '4 household members + 8 guests');
  assert.deepEqual(view.dietary, ['Vegetarian only']);
});
test('a pending menu stays distinct from a skipped meal and everyone eating out', () => {
  assert.equal(mealPresentation({ ...meal, menu: [] }).title, 'Menu pending');
  assert.equal(mealPresentation({ ...meal, portions: 0, skipped: true }).title, 'No meal needed');
  const out = mealPresentation({ ...meal, portions: 0, guest_count: 0, absent_diner_ids: [1, 2, 3, 4] });
  assert.equal(out.title, 'Eating out');
  assert.equal(out.status, 'No cooking needed');
});
test('absence alone never hides a meal still serving guests', () => {
  const view = mealPresentation({ ...meal, portions: 8, absent_diner_ids: [1, 2, 3, 4] });
  assert.equal(view.noCooking, false);
  assert.equal(view.breakdown, '0 household members + 8 guests');
});
