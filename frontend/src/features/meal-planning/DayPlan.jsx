import { useEffect, useState } from 'react';
import { api } from '../../lib/api.js';
import { displayTime, estimateTime } from '../../lib/dates.js';
import { dayLabel, moveDays } from '../../lib/weeks.js';
import { mealPresentation, mealTitle } from '../../lib/mealPresentation.js';
import './day-plan.css';
import MealSlotPicker from './MealSlotPicker.jsx';

export default function DayPlan({ household, date, onDateChange, openMeal, editMeal, openWeek }) {
  const [schedule, setSchedule] = useState(null);
  const [error, setError] = useState('');
  const [refresh, setRefresh] = useState(0);
  const cook = household.role === 'cook';
  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    setSchedule(null); setError('');
    async function load() {
      try {
        const data = await api(`/households/${household.id}/schedule${date ? `?start_date=${date}` : ''}`, { signal: controller.signal });
        if (active) setSchedule(data);
      } catch (error) { if (active && error.name !== 'AbortError') setError(error.message); }
    }
    load();
    const changed = (event) => { if (event.detail.householdId === household.id) load(); };
    window.addEventListener('kitchen-data-saved', changed);
    window.addEventListener('focus', load);
    return () => { active = false; controller.abort(); window.removeEventListener('kitchen-data-saved', changed); window.removeEventListener('focus', load); };
  }, [household.id, date, refresh]);
  const selected = schedule?.days[0];
  const day = date || selected?.date;
  return <section className="day-plan" aria-labelledby="day-plan-title">
    <header className="day-plan-heading"><div><p className="eyebrow">{!date || day === schedule?.today ? 'Today’s meals' : 'Daily meal plan'}</p><h2 id="day-plan-title">{day ? dayLabel(day, { weekday: 'long', day: 'numeric', month: 'long' }) : 'Today'}</h2></div><button onClick={() => openWeek(day)}>View full week</button></header>
    <div className="day-controls"><button disabled={!day} onClick={() => onDateChange(moveDays(day, -1))}>← <span>Previous day</span></button><button onClick={() => { onDateChange(null); setRefresh((value) => value + 1); }}>Today</button><button disabled={!day} onClick={() => onDateChange(moveDays(day, 1))}><span>Next day</span> →</button><span className="hint">{household.timezone}</span></div>
    <MealSlotPicker disabled={!day} onSelect={(slot) => openMeal(day, slot)} />
    {error ? <div className="plan-load-error" role="alert"><p>Could not load this day’s meals. {error}</p><button onClick={() => setRefresh((value) => value + 1)}>Retry meals</button></div> : !schedule ? <p role="status">Loading today’s meals…</p> : !selected?.meals.length ? <div className="panel"><p>No meal slots were returned for this date.</p><button onClick={() => setRefresh((value) => value + 1)}>Reload meals</button></div> : <div className="day-meals" role="region" aria-label="Daily meals">{['breakfast', 'lunch', 'dinner'].map((slot) => {
      const meal = selected.meals.find((meal) => meal.slot === slot);
      if (!meal) return <article className="daily-meal" key={slot}><p className="eyebrow">{mealTitle(slot)}</p><h3>Meal information unavailable</h3><button onClick={() => setRefresh((value) => value + 1)}>Retry meals</button></article>;
      const view = mealPresentation(meal);
      const task = meal.cooking_tasks[0];
      return <article className={`daily-meal${view.noCooking ? ' no-cooking' : ''}`} key={slot} aria-label={`${mealTitle(slot)} plan`}>
        <div className="daily-meal-top"><p className="eyebrow">{mealTitle(slot)} · {displayTime(meal.serving_time)}</p><span className="meal-state">{view.status}</span></div>
        <h3>{view.title}</h3>
        {view.noCooking ? <p className="daily-no-cooking">{view.eatingOut ? 'Eating out · No cooking needed' : meal.skipped ? 'Meal marked as skipped · No cooking needed' : 'No diners · No cooking needed'}</p> : <><p className="daily-diners"><strong>{meal.portions} people</strong>{view.breakdown && <span> · {view.breakdown}</span>}</p>{view.dietary.length > 0 && <p className="daily-diet">{view.dietary.join(' · ')}</p>}{meal.is_party && <p className="daily-party">Household {slot} party</p>}{view.pending && <p className="daily-pending">{cook ? 'Choose dishes to finish this meal’s plan.' : 'Your cook hasn’t chosen the dishes yet.'}</p>}{cook && !meal.serving_time && <p className="daily-blocker">Serving time needed from the household before preparation can be scheduled.</p>}{cook && task && !meal.completed_at && <p className="daily-start">Estimated start · {estimateTime(task.estimated_start, household.timezone)}</p>}{meal.needs_review && <div className="daily-blocker">{meal.menu_conflicts.map((issue, index) => <p key={index}>{issue.message}</p>)}</div>}</>}
        <div className="daily-meal-actions">{cook ? <button className="primary" onClick={() => view.pending ? editMeal(day, slot) : openMeal(day, slot)}>{view.pending ? 'Choose dishes' : view.noCooking ? 'View meal' : 'View cooking plan'}</button> : <><button className="primary" onClick={() => openMeal(day, slot)}>{view.pending ? `Choose ${slot} options` : 'View meal'}</button>{!meal.completed_at && <button className="text-button" onClick={() => editMeal(day, slot)}>Edit {slot} details</button>}</>}</div>
      </article>;
    })}</div>}
    {household.demo && <p className="day-demo-hint">Demo scenario: <button className="text-button" onClick={() => onDateChange(household.demo.friday)}>Friday {household.demo.friday}</button><button className="text-button" onClick={() => onDateChange(household.demo.saturday)}>Saturday {household.demo.saturday}</button>. Today uses the household’s actual local date.</p>}
  </section>;
}
