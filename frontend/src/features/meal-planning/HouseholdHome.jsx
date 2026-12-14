import { useEffect, useState } from 'react';
import { api } from '../../lib/api.js';
import { displayTime, estimateTime } from '../../lib/dates.js';
import { dayLabel, moveDays } from '../../lib/weeks.js';
import { mealPresentation, mealTitle } from '../../lib/mealPresentation.js';
import MealChoices from './MealChoices.jsx';
import MealDetails from './MealDetails.jsx';
import MarkPrepared from '../cook-schedule/MarkPrepared.jsx';
import AssistantPanel from '../assistant/AssistantPanel.jsx';
import DishRequests from '../cook-schedule/DishRequests.jsx';
import { SavedMenu } from '../recipes/SavedMenu.jsx';
import KitchenIcon from '../../components/KitchenIcon.jsx';
import MealAttendance from './MealAttendance.jsx';
import MealIdeas from './MealIdeas.jsx';
import { GroceryApprovalNotice } from '../households/MyCook.jsx';
import './home.css';

export default function HouseholdHome({ household, user, date, onDateChange, selectedSlot, onSelectSlot, openWeek, openGroceries, openCook, inbox }) {
  const [schedule, setSchedule] = useState(null), [error, setError] = useState(''), [notice, setNotice] = useState('');
  const [refresh, setRefresh] = useState(0), [choosing, setChoosing] = useState(null);
  const cook = household.role === 'cook';
  useEffect(() => {
    const controller = new AbortController(); let active = true;
    setSchedule(null); setError(''); setChoosing(selectedSlot || null);
    async function load() {
      try { const value = await api(`/households/${household.id}/schedule${date ? `?start_date=${date}` : ''}`, { signal: controller.signal }); if (active) { setSchedule(value); setError(''); } }
      catch (e) { if (active && e.name !== 'AbortError') setError(e.message); }
    }
    const changed = (event) => { if (event.detail.householdId === household.id) load(); };
    load(); const timer = setInterval(() => { if (!document.hidden) load(); }, 20000);
    window.addEventListener('focus', load); window.addEventListener('kitchen-data-saved', changed);
    return () => { active = false; controller.abort(); clearInterval(timer); window.removeEventListener('focus', load); window.removeEventListener('kitchen-data-saved', changed); };
  }, [household.id, date, cook, refresh, selectedSlot]);
  const day = schedule?.days[0];
  const label = day?.date === schedule?.today ? 'Today’s meals' : day?.date === moveDays(schedule?.today || '2000-01-01', 1) ? 'Tomorrow’s meals' : 'Your meal plan';
  const nowTime = new Intl.DateTimeFormat('en-GB', { timeZone: household.timezone, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).format(new Date());
  const upcoming = day?.date >= schedule?.today ? day.meals.find((m) => !m.completed_at && !m.skipped && m.portions > 0 && (day.date > schedule.today || m.serving_time?.slice(0, 5) >= nowTime))?.slot : null;
  function saved(message) { setNotice(message); setChoosing(null); onSelectSlot(null); setRefresh((n) => n + 1); inbox?.refresh(); }
  return <section className="simple-home" aria-labelledby="home-title">
    <header className="home-heading"><div><p className="eyebrow">{cook ? household.name : 'A little less planning. A little more home.'}</p><h1 id="home-title">{cook ? 'Cooking plan' : `Hello, ${user.name.split(' ')[0]}!`}</h1><p>{cook ? 'What to prepare, for how many people, and when.' : 'Your meals, your people, all in one place.'}</p></div>{!cook && <button onClick={() => openWeek(day?.date)}>View calendar</button>}</header>
    <div className="home-date-bar"><div><h2>{label}</h2>{day && <p>{dayLabel(day.date, { weekday: 'long', day: 'numeric', month: 'long' })}</p>}</div><div className="day-toggle" aria-label="Meal day"><button aria-pressed={!date || date === schedule?.today} onClick={() => onDateChange(null)}>Today</button><button aria-pressed={!!date && date === moveDays(schedule?.today || '2000-01-01', 1)} disabled={!schedule} onClick={() => onDateChange(moveDays(schedule.today, 1))}>Tomorrow</button></div><label className="home-date-input">View date<input type="date" value={day?.date || ''} onChange={(e) => { if (e.target.value) onDateChange(e.target.value); }} /></label><div className="button-row"><button aria-label="Previous day" disabled={!day} onClick={() => onDateChange(moveDays(day.date, -1))}>←</button><button aria-label="Next day" disabled={!day} onClick={() => onDateChange(moveDays(day.date, 1))}>→</button></div></div>
    {notice && <p className="success" role="status">{notice}</p>}
    {error ? <div className="error" role="alert"><p>Could not load your meals. {error}</p><button onClick={() => setRefresh((n) => n + 1)}>Retry meals</button></div> : !schedule ? <p role="status">Loading your meals…</p> : !day?.meals.length ? <p role="alert">Meal information is unavailable. <button onClick={() => setRefresh((n) => n + 1)}>Retry meals</button></p> : <div className="simple-meals" role="region" aria-label="Daily meals">{['breakfast', 'lunch', 'dinner'].map((slot) => {
      const meal = day.meals.find((m) => m.slot === slot);
      if (!meal) return <article key={slot}><h3>{mealTitle(slot)}</h3><p>Meal information unavailable.</p></article>;
      const view = mealPresentation(meal);
      return <article className={`simple-meal${meal.completed_at ? ' is-prepared' : ''}${upcoming === slot ? ' is-upcoming' : ''}`} aria-label={`${mealTitle(slot)} plan`} key={slot}>
        {upcoming === slot && <p className="upcoming-label">Next on the table</p>}
        <div className="meal-card-heading"><span className={`meal-symbol ${slot}`}><KitchenIcon name={slot} /></span><div><p className="eyebrow">{mealTitle(slot)}</p><p className="meal-clock">{displayTime(meal.serving_time)}</p></div><span className="badge">{meal.completed_at ? 'Prepared' : meal.started_at ? 'Cooking' : view.noCooking ? 'No cooking needed' : view.pending ? 'Choose a meal' : 'Confirmed menu'}</span></div>
        <h3>{view.title}</h3>
        {view.noCooking ? <p>{view.eatingOut ? 'Eating out · No cooking needed' : 'No cooking needed for this meal.'}</p> : <><p className="meal-people"><strong>{meal.portions} {meal.portions === 1 ? 'person' : 'people'}</strong>{view.breakdown && ` · ${view.breakdown}`}</p>{view.dietary.length > 0 && <p className="daily-diet">{view.dietary.join(' · ')}</p>}{meal.is_party && <p className="hint">Family {slot} party</p>}{view.pending && <p className="muted">{cook ? 'Waiting for the household to choose and confirm dishes.' : 'Pick your dishes, or ask the kitchen assistant below.'}</p>}{meal.needs_review && <div className="error">{meal.menu_conflicts.map((c, i) => <p key={i}>{c.message}</p>)}</div>}</>}
        {!cook && view.pending && <MealIdeas key={meal.version} household={household} meal={meal} onSaved={saved} />}
        {!cook && !meal.completed_at && !view.noCooking && <button className="primary" aria-expanded={choosing === slot} onClick={() => setChoosing(choosing === slot ? null : slot)}>{view.pending ? `Choose ${slot}` : `Change ${slot}`}</button>}
        {!cook && choosing === slot && !view.noCooking && !meal.completed_at && <MealChoices key={`${slot}-${meal.version}`} household={household} meal={meal} onSaved={saved} onCancel={() => setChoosing(null)} />}
        {!cook && <MealAttendance key={`attendance-${meal.version}`} household={household} meal={meal} onSaved={saved} />}
        {!cook && !meal.completed_at && <details className="meal-options"><summary>People & dietary needs</summary><MealDetails key={meal.version} household={household} meal={meal} onSaved={saved} /></details>}
        {cook && !view.pending && !view.noCooking && !meal.completed_at && <MarkPrepared key={`${slot}-${meal.version}`} household={household} meal={meal} onSaved={saved} />}
        {cook && meal.menu.length > 0 && <details className="cooking-detail"><summary>View cooking details</summary>{meal.cooking_tasks[0] && <p className="hint">Estimated start: {estimateTime(meal.cooking_tasks[0].estimated_start, household.timezone)}</p>}<SavedMenu meal={meal} /></details>}
      </article>;
    })}</div>}
    {!cook && <GroceryApprovalNotice household={household} openCook={openCook} />}
    {!cook && day && <AssistantPanel compact key={`${household.id}-${day.date}`} household={household} context={{ surface: 'calendar', meal_date: day.date, slot: null }} onApplied={() => saved('Meal plan saved. Your cook can see the confirmed changes.')} />}
    {cook && <><div className="home-groceries"><div><h2>Grocery requirements</h2><p>One list for the upcoming meals.</p></div><button onClick={() => openGroceries()}>View groceries</button></div><details id="cook-requests" className="household-updates"><summary>Household updates{inbox.data?.unread_count ? ` · ${inbox.data.unread_count} new` : ''}</summary><DishRequests readOnly household={household} inbox={inbox} openMeal={(date, slot) => { onSelectSlot(slot); onDateChange(date); }} /></details></>}
    {household.demo && <p className="hint demo-date-links">Demo dates: <button className="text-button" onClick={() => onDateChange(household.demo.friday)}>Friday {household.demo.friday}</button><button className="text-button" onClick={() => onDateChange(household.demo.saturday)}>Saturday {household.demo.saturday}</button></p>}
  </section>;
}
