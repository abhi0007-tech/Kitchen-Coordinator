import { useEffect, useState } from 'react';

import { displayTime } from '../../lib/dates.js';
import { SavedMenu } from '../recipes/SavedMenu.jsx';
import { api } from '../../lib/api.js';
import MealCompletion from './MealCompletion.jsx';
import { initialScheduleDate } from '../../demo/navigation.js';

export default function TodayTomorrow({ household, openMeal, checkIngredients }) {
  const [previewDate, setPreviewDate] = useState(() => initialScheduleDate(household));
  const [schedule, setSchedule] = useState(null);
  const [error, setError] = useState('');
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    const controller = new AbortController(); setSchedule(null); setError('');
    api(`/households/${household.id}/schedule${previewDate ? `?start_date=${previewDate}` : ''}`, { signal: controller.signal })
      .then(setSchedule).catch((error) => { if (error.name !== 'AbortError') setError(error.message); });
    return () => controller.abort();
  }, [household.id, previewDate, refresh]);
  return <section aria-labelledby="schedule-title">
    <div className="section-heading"><div><p className="eyebrow">Prepare · check · cook</p><h2 id="schedule-title">Today & Tomorrow</h2><p className="muted">Start with a meal. Choose dishes, check ingredients, then follow the estimated start times.</p></div><button onClick={() => setRefresh((value) => value + 1)}>Refresh schedule</button></div>
    <div className="calendar-navigation"><label>Preview from a specific date<input type="date" value={previewDate} onChange={(event) => setPreviewDate(event.target.value)} /></label><button onClick={() => setPreviewDate('')}>Use household today</button></div>
    {schedule && <p className="hint">Household time zone: {schedule.timezone}. {schedule.is_preview ? 'Previewing selected dates.' : `Today in your household: ${schedule.today}.`}</p>}
    {error && <p className="error" role="alert">{error} <button onClick={() => setRefresh((value) => value + 1)}>Retry</button></p>}
    {!schedule && !error && <p role="status">Loading the kitchen schedule…</p>}
    {schedule?.days.map((day) => <section className="schedule-day" key={day.date}>
      <h3>{day.label} <span className="muted">· {new Date(`${day.date}T12:00:00`).toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' })}</span></h3>
      <div className="schedule-grid">{day.meals.map((meal) => <article className="panel schedule-meal" key={meal.slot}>
        <div className="section-heading"><h3 className="capitalize">{meal.slot}</h3><span className="badge">{meal.skipped ? 'Skipped' : `${meal.portions} portions`}{meal.is_party && !meal.skipped ? ' · Party' : ''}</span></div>
        <p>Serving: <strong>{meal.serving_time ? displayTime(meal.serving_time) : 'Time needed'}</strong></p>
        {meal.dietary_rule && <p className="meal-rule">{meal.dietary_rule}</p>}
        <SavedMenu meal={meal} compact />
        {meal.is_party && !meal.completed_at && <button onClick={() => openMeal(meal.meal_date, meal.slot)}>Open party review</button>}
        <MealCompletion household={household} meal={meal} onCompleted={() => setRefresh((v) => v + 1)} />
        <button onClick={() => openMeal(meal.meal_date, meal.slot)}>{meal.completed_at ? 'Open completed meal' : household.role === 'cook' ? meal.menu.length ? 'Edit menu' : 'Choose dishes' : 'Open meal'}</button>
        {meal.menu.length > 0 && !meal.skipped && <button onClick={() => checkIngredients(meal.meal_date, meal.slot, schedule.days[0].date, schedule.days[schedule.days.length - 1].date)}>{household.role === 'cook' ? 'Check ingredients' : 'View ingredients'}</button>}
      </article>)}</div>
    </section>)}
  </section>;
}
