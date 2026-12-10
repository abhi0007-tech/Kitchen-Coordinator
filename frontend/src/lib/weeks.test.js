import assert from 'node:assert/strict';
import test from 'node:test';
import { moveDays, weekStart, weekDays, dayLabel } from './weeks.js';

test('week dates span month/year boundaries without changing local date semantics', () => {
  assert.equal(weekStart('2027-01-03'), '2026-12-28');
  assert.equal(weekStart('2026-12-07'), '2026-12-07');
  assert.equal(moveDays('2026-12-28', 7), '2027-01-04');
  assert.deepEqual(weekDays('2026-12-28'), ['2026-12-28', '2026-12-29', '2026-12-30', '2026-12-31', '2027-01-01', '2027-01-02', '2027-01-03']);
  assert.equal(dayLabel('2026-12-05', { weekday: 'long' }), 'Saturday');
});
