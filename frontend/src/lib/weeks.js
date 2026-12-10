// Date-only arithmetic uses noon UTC so browser DST cannot shift a menu date.
export function moveDays(value, amount) {
  const day = new Date(`${value}T12:00:00Z`);
  day.setUTCDate(day.getUTCDate() + amount);
  return day.toISOString().slice(0, 10);
}
export function weekStart(value) {
  const weekday = new Date(`${value}T12:00:00Z`).getUTCDay();
  return moveDays(value, -((weekday + 6) % 7));
}
export function weekDays(start) { return Array.from({ length: 7 }, (_, index) => moveDays(start, index)); }
export function dayLabel(value, options = { weekday: 'long', day: 'numeric', month: 'short' }) {
  return new Intl.DateTimeFormat('en-IN', { ...options, timeZone: 'UTC' }).format(new Date(`${value}T12:00:00Z`));
}
