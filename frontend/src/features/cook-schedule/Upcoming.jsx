import useKitchenData from '../../lib/useKitchenData.js';
import { moveDays, dayLabel } from '../../lib/weeks.js';
import { displayTime } from '../../lib/dates.js';
import { mealPresentation, mealTitle } from '../../lib/mealPresentation.js';

export default function Upcoming({ household, openMeal }) {
  const clock = useKitchenData(household.id, '/schedule');
  const start = clock.data && moveDays(clock.data.today, 1), end = clock.data && moveDays(clock.data.today, 7);
  const plan = useKitchenData(household.id, start ? `/meals?start=${start}&end=${end}` : null);
  const days = [...new Set(plan.data?.map((m) => m.meal_date) || [])];
  const error = clock.error || plan.error;
  return <section className="cook-upcoming"><header className="home-heading"><div><p className="eyebrow">A little preparation ahead</p><h1>Upcoming</h1><p>Next seven days, starting tomorrow. {household.timezone}.</p></div></header>
    {error ? <p className="error" role="alert">{error} <button onClick={() => { clock.refresh(); plan.refresh(); }}>Retry upcoming meals</button></p> : !plan.data ? <p role="status">Loading upcoming meals…</p> : days.map((day) => <section className="upcoming-day" key={day}><h2>{day === start ? 'Tomorrow · ' : ''}{dayLabel(day)}</h2>{plan.data.filter((m) => m.meal_date === day).map((meal) => { const view = mealPresentation(meal); return <article className="panel upcoming-meal" key={meal.slot}>
      <div><p className="eyebrow">{mealTitle(meal.slot)} · {displayTime(meal.serving_time)}</p><h3>{view.title}</h3><p>{view.noCooking ? 'Skipped · No cooking needed' : `${meal.portions} people`}{view.dietary.length ? ` · ${view.dietary.join(' · ')}` : ''}</p>{meal.is_party && <span className="badge">Special occasion</span>}</div>
      <button onClick={() => openMeal(day, meal.slot)}>View {meal.slot}</button>
    </article>; })}</section>)}
  </section>;
}
