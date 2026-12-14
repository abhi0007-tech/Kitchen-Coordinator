import assert from 'node:assert/strict';
import test from 'node:test';
import { attendanceEdit, mealEdit, monthDates } from './meals.js';

const meal = { usual_diners: [{ id: 1 }, { id: 2 }], absent_diner_ids: [1], guest_count: 0,
  skipped: false, is_party: true, dietary_rule: 'Vegetarian', dietary_tags: ['vegetarian'], serving_time: '19:00', version: 'saved-version' };

test('attendance toggles retain saved rules, guests and revision; zero diners skips, returning reopens', () => {
  const absent = attendanceEdit(meal, 2, false);
  assert.deepEqual(absent.absent_diner_ids, [1, 2]);
  assert.equal(absent.skipped, true);
  assert.equal(absent.dietary_rule, 'Vegetarian');
  assert.equal(absent.expected_version, meal.version);
  assert.equal(attendanceEdit({ ...meal, ...absent }, 1, true).skipped, false);
  assert.equal(attendanceEdit({ ...meal, guest_count: 8 }, 2, false).skipped, false);
  assert.deepEqual(attendanceEdit({ ...meal, absent_diner_ids: [1, 2] }, 2, false).absent_diner_ids, [1, 2]);
});

test('small edits preserve party and dietary fields without sending derived portions', () => {
  const result = mealEdit({ ...meal, portions: 12 }, { guest_count: 6 });
  assert.equal(result.guest_count, 6);
  assert.equal(result.is_party, true);
  assert.equal('portions' in result, false);
});

test('monthly calendar handles leap years and Monday column alignment', () => {
  assert.equal(monthDates('2028-02').dates.length, 29);
  assert.equal(monthDates('2026-02').dates.length, 28);
  assert.equal(monthDates('2026-12').offset, 1);
  assert.deepEqual([monthDates('2026-12').start, monthDates('2026-12').end], ['2026-12-01', '2026-12-31']);
});
