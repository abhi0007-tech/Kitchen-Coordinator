// Preserve all saved meal fields when a small control edits attendance or guests.
export function mealEdit(meal, patch = {}) {
  return { ...Object.fromEntries(['absent_diner_ids', 'guest_count', 'skipped', 'is_party',
    'serving_time', 'dietary_rule', 'dietary_tags'].map((key) => [key, meal[key]])),
    expected_version: meal.version, ...patch };
}

export function attendanceEdit(meal, personId, attending) {
  const absent = new Set(meal.absent_diner_ids);
  if (attending) absent.delete(personId); else absent.add(personId);
  return mealEdit(meal, { absent_diner_ids: [...absent],
    skipped: meal.guest_count === 0 && meal.usual_diners.every((person) => absent.has(person.id)) });
}

export function monthDates(value) {
  const [year, month] = value.split('-').map(Number);
  const start = `${year}-${String(month).padStart(2, '0')}-01`;
  const count = new Date(year, month, 0).getDate();
  return { start, end: `${start.slice(0, 8)}${count}`, offset: (new Date(year, month - 1, 1).getDay() + 6) % 7,
    dates: Array.from({ length: count }, (_, i) => `${start.slice(0, 8)}${String(i + 1).padStart(2, '0')}`) };
}
