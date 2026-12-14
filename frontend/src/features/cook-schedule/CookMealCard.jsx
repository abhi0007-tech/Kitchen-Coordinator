import { useState } from 'react';
import { api } from '../../lib/api.js';
import useKitchenData from '../../lib/useKitchenData.js';
import { ingredientState } from '../../lib/cookPresentation.js';
import { displayTime } from '../../lib/dates.js';
import { mealPresentation, mealTitle } from '../../lib/mealPresentation.js';
import { SavedMenu } from '../recipes/SavedMenu.jsx';
import MarkPrepared from './MarkPrepared.jsx';
import IngredientChecklist from './IngredientChecklist.jsx';

export default function CookMealCard({ household, meal, open, onOpen, onSaved, openGroceries, window }) {
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  const view = mealPresentation(meal), active = !view.noCooking && !view.pending && !meal.completed_at;
  const start = window?.start < meal.meal_date ? window.start : meal.meal_date;
  const end = window?.end > meal.meal_date ? window.end : meal.meal_date;
  const ingredients = useKitchenData(household.id, active ? `/meals/${meal.meal_date}/${meal.slot}/ingredients?start=${start}&end=${end}` : null);
  async function begin() {
    setBusy(true); setError('');
    try { await api(`/households/${household.id}/meals/${meal.meal_date}/${meal.slot}/start`, { method: 'POST', body: { expected_version: meal.version } }); onSaved('Cooking started. The household can see your progress.'); }
    catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  const ready = ingredients.data?.items.every((i) => ingredientState(i) === 'Available');
  return <article className={`simple-meal cook-meal${open ? ' is-open' : ''}${meal.completed_at ? ' is-prepared' : ''}`} aria-label={`${mealTitle(meal.slot)} plan`}>
    <div className="section-heading"><p className="eyebrow">{mealTitle(meal.slot)} · {displayTime(meal.serving_time)}</p><span className="badge">{meal.completed_at ? 'Completed' : view.noCooking ? 'Skipped' : meal.started_at ? 'Cooking' : view.pending ? 'Menu pending' : 'Menu confirmed'}</span></div>
    <h3>{view.title}</h3>{!view.noCooking && <p className="meal-people"><strong>{meal.portions} {meal.portions === 1 ? 'person' : 'people'}</strong>{view.breakdown && ` · ${view.breakdown}`}</p>}
    {view.dietary.length > 0 && <p className="daily-diet">{view.dietary.join(' · ')}</p>}{meal.is_party && <p className="badge">Special occasion</p>}
    {view.noCooking && <p>{view.eatingOut ? 'Eating out · No cooking needed' : 'No cooking needed for this meal.'}</p>}
    {view.pending && <p>Waiting for the household to choose and confirm dishes.</p>}
    {meal.needs_review && <div role="alert" className="error">{meal.menu_conflicts.map((c, i) => <p key={i}>{c.message}</p>)}</div>}
    {active && <><p className="readiness" role="status">{ingredients.error ? 'Ingredient readiness unavailable' : !ingredients.data ? 'Checking ingredient readiness…' : ready ? 'Ingredients available' : 'Ingredients need attention'}</p>
      <div className="cook-actions"><button onClick={() => onOpen(!open)} aria-expanded={open}>Check ingredients</button>{!meal.started_at && <button className="primary" disabled={busy || meal.needs_review} onClick={begin}>{busy ? 'Starting…' : 'Start cooking'}</button>}<MarkPrepared household={household} meal={meal} label="Mark completed" onSaved={onSaved} /></div></>}
    {error && <p role="alert" className="error">{error} <button onClick={() => onSaved('Reloaded this meal. Please review it.')}>Reload meal</button></p>}
    {meal.menu.length > 0 && <details className="cooking-detail" open={open} onToggle={(e) => { if (e.currentTarget.open !== open) onOpen(e.currentTarget.open); }}><summary>View cooking details</summary><h4>Meal details & scaled ingredients</h4><SavedMenu meal={meal} />
      {meal.applicable_rules.length > 0 && <section><h4>Household instructions & allergies</h4><ul>{meal.applicable_rules.map((r) => <li key={r.id}>{r.description} · {r.strictness}</li>)}</ul></section>}
      {meal.menu.filter((r) => r.instructions).map((r) => <details key={r.id}><summary>{r.name} · Recipe instructions</summary><p>{r.instructions}</p></details>)}
      {active && (ingredients.error ? <p role="alert" className="error">{ingredients.error}<button onClick={ingredients.refresh}>Retry ingredient readiness</button></p> : !ingredients.data ? <p role="status">Loading ingredients…</p> : <IngredientChecklist household={household} meal={meal} items={ingredients.data.items} onSaved={ingredients.refresh} />)}
      {active && <button onClick={() => openGroceries({ start, end, meal_date: meal.meal_date, slot: meal.slot })}>Open this meal’s groceries</button>}
    </details>}
  </article>;
}
