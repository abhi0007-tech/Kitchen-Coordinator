import { useEffect, useState } from 'react';

import { api } from '../../lib/api.js';
import { displayTime, householdDate } from '../../lib/dates.js';
import { moveDays, weekStart, weekDays, dayLabel } from '../../lib/weeks.js';
import { mealPresentation } from '../../lib/mealPresentation.js';
import './weekly.css';

const slots = ['breakfast', 'lunch', 'dinner'];

export default function WeeklyMealPlan({ household, openMeal, openGroceries, initialWeek, initialDay, onWeekChange, onDayChange }) {
  const [start, setStart] = useState(() => initialWeek || weekStart(household.demo?.friday || householdDate(household.timezone)));
  const [selectedDay, setSelectedDay] = useState(initialDay || '');
  const [region, setRegion] = useState('North India');
  const [diet, setDiet] = useState('vegetarian');
  const [minutes, setMinutes] = useState('90');
  const [board, setBoard] = useState(null);
  const [draft, setDraft] = useState(null);
  const [choices, setChoices] = useState([]);
  const [editing, setEditing] = useState(null);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [refresh, setRefresh] = useState(0);
  const cook = household.role === 'cook';
  const endpoint = `/households/${household.id}/weekly-plan`;
  function restore(value) {
    setDraft(value); setChoices(value?.menus || []); setEditing(null);
  }
  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    setLoading(true); setBoard(null); setError(''); setNotice(''); restore(null);
    async function refresh(restoreDraft = false) {
      try {
        const data = await api(`${endpoint}?start=${start}&region=${encodeURIComponent(region)}`, { signal: controller.signal });
        if (active) { setBoard(data); if (restoreDraft) restore(data.draft); }
      } catch (error) { if (active && error.name !== 'AbortError') setError(error.message); }
      finally { if (active) setLoading(false); }
    }
    refresh(true);
    const changed = (event) => { if (event.detail.householdId === household.id) refresh(); };
    const focused = () => refresh();
    window.addEventListener('kitchen-data-saved', changed);
    window.addEventListener('focus', focused);
    return () => { active = false; controller.abort(); window.removeEventListener('kitchen-data-saved', changed); window.removeEventListener('focus', focused); };
  }, [endpoint, start, region, household.id, refresh]);
  useEffect(() => { onWeekChange?.(start); }, [start, onWeekChange]);

  async function reload() {
    const data = await api(`${endpoint}?start=${start}&region=${encodeURIComponent(region)}`);
    setBoard(data); restore(data.draft);
  }
  async function suggest() {
    setBusy(true); setError(''); setNotice('');
    try {
      restore(await api(`${endpoint}/drafts`, { method: 'POST', body: {
        client_key: crypto.randomUUID(), start, region, diet, available_minutes: Number(minutes),
      } }));
    } catch (error) { setError(error.message); }
    finally { setBusy(false); }
  }
  async function draftAction(action) {
    setBusy(true); setError(''); setNotice('');
    try {
      const result = await api(`${endpoint}/drafts/${draft.id}${action === 'edit' ? '' : `/${action}`}`, {
        method: action === 'edit' ? 'PATCH' : 'POST', body: { version: draft.version, ...(action === 'edit' ? { menus: choices } : {}) },
      });
      if (action === 'edit') restore(result);
      else {
        await reload();
        setNotice(action === 'confirm' ? 'Weekly menu saved. Your household and cook now see the same plan.' : 'Draft discarded. Saved meals are unchanged.');
      }
    } catch (error) {
      if (error.detail?.current) restore(error.detail.current.status === 'preview' ? error.detail.current : null);
      setError(error.message);
    } finally { setBusy(false); }
  }
  function changeDish(date, slot, index, value) {
    setChoices((current) => current.map((menu) => menu.date === date && menu.slot === slot ? {
      ...menu, recipe_ids: menu.recipe_ids.map((id, position) => position === index ? Number(value) : id), reason: 'Edited by the cook; server checks still apply.',
    } : menu));
  }
  const meals = draft?.preview.meals || board?.meals || [];
  const recipes = new Map((board?.recipes || []).map((recipe) => [recipe.id, recipe]));
  const guide = draft?.preview.guide || board?.guide;
  const hasEdits = draft && JSON.stringify(choices) !== JSON.stringify(draft.menus);
  const savedCount = (board?.meals || []).filter((meal) => meal.menu.length && !meal.skipped).length;
  const emptyMeals = (board?.meals || []).some((meal) => !meal.menu.length && !meal.skipped && !meal.completed_at && meal.portions > 0);
  const activeDay = weekDays(start).includes(selectedDay) ? selectedDay : weekDays(start).includes(board?.today) ? board.today : start;
  const moveWeek = (amount) => { setStart(moveDays(start, amount)); };
  return <section className="weekly-plan" aria-labelledby="weekly-title" aria-busy={loading}>
    <header className="weekly-heading"><div><p className="eyebrow">Your week, served simply</p><h2 id="weekly-title">What’s cooking this week?</h2><p className="muted">Breakfast, lunch, and dinner in one place. Open a meal to request dishes, change diners, or view the cooking plan.</p></div><span className="week-count">{savedCount} of 21 menus saved</span></header>
    <div className="week-toolbar"><div className="week-navigation"><button disabled={busy} aria-label="Previous week" onClick={() => moveWeek(-7)}>←</button><label>Week of<input type="date" value={start} disabled={busy} onChange={(event) => { if (event.target.value) setStart(weekStart(event.target.value)); }} /></label><button disabled={busy} aria-label="Next week" onClick={() => moveWeek(7)}>→</button></div><button disabled={busy} onClick={() => setStart(weekStart(household.demo?.friday || householdDate(household.timezone)))}>{household.demo ? 'Demo week' : 'This week'}</button><span className="hint">{board?.timezone || household.timezone}</span></div>
    {error && <div className="error" role="alert"><p>Could not load or update the weekly plan. {error}</p><button onClick={() => setRefresh((value) => value + 1)}>Retry weekly plan</button></div>}{notice && <p className="success" role="status">{notice}</p>}
    {loading ? <p role="status">Opening the weekly menu…</p> : board && <>
      <div className="weekly-suggestion-bar"><div><span className="season-dot" aria-hidden="true" /><strong>{guide?.description}</strong><p>{draft ? 'Review the suggested dishes below. Nothing is saved yet.' : cook ? 'Let the assistant fill empty meals with a varied Indian menu. Your saved menus stay as they are.' : 'Open any meal to choose dish requests for your cook or adjust diners. Saved menus appear here for everyone.'}</p></div>
        {!draft && cook && <button className="primary" disabled={busy || !board.available || !emptyMeals} onClick={suggest}>{busy ? 'Planning your week…' : !emptyMeals ? 'Week planned' : board.mode === 'demo' ? 'Suggest sample week' : 'Suggest my week'}</button>}
      </div>
      {!draft && cook && <details className="weekly-options"><summary>Suggestion preferences · {region} · {diet === 'mixed' ? 'Mixed diet' : 'Vegetarian'}</summary><div className="weekly-options-grid"><label>Indian region<select value={region} disabled={busy} onChange={(event) => setRegion(event.target.value)}>{['North India', 'South India', 'Western India'].map((value) => <option key={value}>{value}</option>)}</select></label><label>Menu style<select value={diet} disabled={busy} onChange={(event) => setDiet(event.target.value)}><option value="vegetarian">Vegetarian</option><option value="mixed">Mixed diet</option></select></label><label>Maximum minutes per meal<select value={minutes} disabled={busy} onChange={(event) => setMinutes(event.target.value)}>{[45, 60, 90, 120].map((value) => <option key={value} value={value}>{value} minutes</option>)}</select></label></div><p className="hint">Mandatory food rules always apply. Weekly targets and grocery preferences guide suggestions.</p></details>}
      <p className="weekly-guide-note">{guide?.note} {board.mode === 'demo' ? 'Demo suggestions are offline examples, not a live LLM response.' : 'Suggestions use the configured server-side LLM.'}</p>
      {!board.available && cook && <p className="hint">The assistant is not configured. Open any meal and choose dishes manually.</p>}
      {board.samples?.length > 0 && !draft && <p className="sample-legend"><span>Example</span> Muted dishes show a sample week. They are not saved and do not add to your grocery list.</p>}
      {draft && <div className="weekly-draft-banner" role="status"><strong>Review your week · {draft.menus.length} proposed menus</strong><p>Dish quantities and groceries use the confirmed diners. Default meal times are 8 AM breakfast, 1 PM lunch, and 7 PM dinner; saved times are kept. Party approvals still apply; prices are not estimated here.</p>{draft.preview.message && <p>{draft.preview.message}</p>}<div className="button-row"><button className="primary" disabled={busy || hasEdits || editing !== null || !draft.menus.length} onClick={() => draftAction('confirm')}>{busy ? 'Working…' : 'Confirm weekly menu'}</button><button disabled={busy} onClick={() => draftAction('discard')}>Discard draft</button></div></div>}
      {draft?.preview.issues?.map((issue, index) => <p className="error" key={index}>{dayLabel(issue.date)} {issue.slot}: {issue.message}</p>)}
      <nav className="week-jump" aria-label="Choose a day">{weekDays(start).map((day) => <button key={day} aria-label={dayLabel(day)} aria-pressed={activeDay === day} onClick={() => { setSelectedDay(day); onDayChange?.(day); }}>{dayLabel(day, { weekday: 'short' })}<span>{dayLabel(day, { day: 'numeric' })}</span></button>)}</nav>
      {!board.meals.length && <p>No meal slots were returned for this week. <button onClick={() => setRefresh((value) => value + 1)}>Reload weekly meals</button></p>}
      <div className="weekly-grid" aria-label="Seven-day meal plan">{weekDays(start).map((day) => <article id={`week-day-${day}`} className={`week-day${day === board.today ? ' is-today' : ''}${day === activeDay ? ' is-selected-day' : ''}`} key={day} aria-label={dayLabel(day)}>
        <header className="week-day-heading"><div><h3>{dayLabel(day, { weekday: 'long' })}</h3><span>{dayLabel(day, { day: 'numeric', month: 'short' })}</span></div>{day === board.today && <span className="today-chip">Today</span>}</header>
        <div className="week-day-meals">{slots.map((slot) => {
          const meal = meals.find((meal) => meal.meal_date === day && meal.slot === slot);
          if (!meal) return null;
          const proposed = draft?.menus.find((menu) => menu.date === day && menu.slot === slot);
          const view = mealPresentation(meal);
          const sample = !draft && !meal.menu.length && board.samples?.find((menu) => menu.date === day && menu.slot === slot);
          const names = sample ? sample.recipe_ids.map((id) => recipes.get(id)?.name).filter(Boolean) : meal.menu.map((dish) => dish.name);
          const key = `${day}-${slot}`;
          const currentChoice = choices.find((menu) => menu.date === day && menu.slot === slot);
          return <section key={slot} className={`week-meal${sample ? ' sample-meal' : ''}${proposed ? ' proposed-meal' : ''}`} aria-label={`${dayLabel(day, { weekday: 'long' })} ${slot}`}>
            <div className="week-meal-label"><span>{slot}</span><span className="week-meal-state">{view.noCooking ? 'No cooking needed' : meal.completed_at ? 'Completed' : proposed ? 'Draft' : sample ? 'Example' : names.length ? 'Saved' : 'Menu pending'}</span></div>
            {view.noCooking ? <p className="week-meal-title">{view.eatingOut ? 'Eating out · No cooking needed' : 'No meal needed'}</p> : <><p className="week-meal-title">{names.join(' + ') || 'Menu pending'}</p><p className="week-meal-meta">{meal.portions} diners · {displayTime(meal.serving_time)}</p>{view.dietary.map((rule) => <p className="week-rule" key={rule}>{rule}</p>)}{!names.length && !cook && <p className="week-reason">Your cook hasn’t chosen the dishes yet.</p>}{meal.needs_review && <p className="error">Menu needs review</p>}{proposed && <p className="week-reason">{proposed.reason}</p>}</>}
            {editing === key && currentChoice ? <form className="weekly-edit" onSubmit={(event) => { event.preventDefault(); draftAction('edit'); }}><p className="hint">Replace a dish. The server checks the meal’s rules before updating the review.</p>{currentChoice.recipe_ids.map((id, index) => <label key={index}>Dish {index + 1}<select aria-label={`Dish ${index + 1}`} value={id} disabled={busy} onChange={(event) => changeDish(day, slot, index, event.target.value)}>{[...recipes.values()].filter((recipe) => recipe.meal_slots.includes(slot)).map((recipe) => <option key={recipe.id} value={recipe.id}>{recipe.name}</option>)}</select></label>)}<div className="button-row"><button className="primary" disabled={busy}>Update review</button><button type="button" disabled={busy} onClick={() => { setChoices(draft.menus); setEditing(null); }}>Cancel</button></div></form> : proposed ? <button className="week-meal-action" disabled={busy || editing !== null} onClick={() => setEditing(key)}>Edit suggestion</button> : <button className="week-meal-action" disabled={busy} onClick={() => openMeal(day, slot)}>{!view.noCooking && view.pending && cook ? 'Choose dishes' : 'View meal'}</button>}
          </section>;
        })}</div>
      </article>)}</div>
      <div className="weekly-footer"><p>{draft ? 'Review only — not saved. Confirm to save these menus to the shared calendar.' : 'Menus stay linked to attendance, cooking times, and one shared grocery list.'}</p><button disabled={busy} onClick={() => openGroceries({ start, end: moveDays(start, 6) })}>Groceries for this week →</button></div>
    </>}
  </section>;
}
