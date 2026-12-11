import { useEffect, useState } from 'react';
import { api } from '../../lib/api.js';
import { displayTime } from '../../lib/dates.js';
import { dayLabel } from '../../lib/weeks.js';
import { mealPresentation, mealTitle } from '../../lib/mealPresentation.js';
import { SavedMenu } from '../recipes/SavedMenu.jsx';
import DishRequest from './DishRequest.jsx';
import MealSlotPicker from './MealSlotPicker.jsx';

export default function MealPlanDetail({ household, selection, selectMeal, editMeal, checkIngredients }) {
  const [meal, setMeal] = useState(null);
  const [groceries, setGroceries] = useState(null);
  const [error, setError] = useState('');
  const [groceryError, setGroceryError] = useState('');
  const [refresh, setRefresh] = useState(0);
  const [groceryRefresh, setGroceryRefresh] = useState(0);
  const { date, slot } = selection;
  const path = `/households/${household.id}/meals/${date}/${slot}`;
  useEffect(() => {
    const controller = new AbortController();
    setMeal(null); setError('');
    api(path, { signal: controller.signal }).then(setMeal).catch((error) => { if (error.name !== 'AbortError') setError(error.message); });
    return () => controller.abort();
  }, [path, refresh]);
  useEffect(() => {
    const controller = new AbortController();
    setGroceries(null); setGroceryError('');
    if (meal?.menu.length && !meal.skipped && meal.portions > 0 && !meal.completed_at) {
      api(`${path}/ingredients?start=${date}&end=${date}`, { signal: controller.signal }).then(setGroceries).catch((error) => { if (error.name !== 'AbortError') setGroceryError(error.message); });
    }
    return () => controller.abort();
  }, [path, date, meal?.version, groceryRefresh]);
  if (error) return <div role="alert" className="plan-load-error"><p>Could not load this meal. {error}</p><button onClick={() => setRefresh((value) => value + 1)}>Retry meal</button></div>;
  if (!meal) return <p role="status">Loading meal details…</p>;
  const view = mealPresentation(meal);
  const cook = household.role === 'cook';
  const needs = groceries?.items.filter((item) => Number(item.remaining_to_buy) > 0 || item.needs_check || item.needs_recheck || item.unit_review) || [];
  return <section className="meal-plan-detail" aria-labelledby="plan-detail-title"><header className="day-plan-heading"><div><p className="eyebrow">{dayLabel(date)} · {mealTitle(slot)} · {displayTime(meal.serving_time)}</p><h2 id="plan-detail-title">{view.title}</h2><p>{meal.portions} people{view.breakdown && ` · ${view.breakdown}`}</p>{view.dietary.length > 0 && <p className="daily-diet">{view.dietary.join(' · ')}</p>}{meal.is_party && <p>Household {slot} party</p>}</div>{!meal.completed_at && <button onClick={() => editMeal(date, slot)}>{cook ? view.pending ? 'Choose dishes' : 'Change dishes' : `Edit ${slot} details`}</button>}</header>
    <MealSlotPicker selected={slot} onSelect={(next) => selectMeal(date, next)} />
    {!cook && !view.noCooking && !meal.completed_at && <DishRequest key={`${date}-${slot}`} householdId={household.id} meal={meal} onSaved={setMeal} />}
    {view.noCooking ? <p className="panel">{view.eatingOut ? 'Eating out · No cooking needed' : 'No meal needed · No cooking needed'}</p> : view.pending ? <p className="panel">{cook ? 'Choose dishes to create the ingredient and preparation plan.' : 'Your cook hasn’t chosen the dishes yet.'}</p> : <section className="panel" aria-label="Cooking plan"><h3>{cook ? 'Cooking plan & scaled ingredients' : 'Menu & ingredients'}</h3><SavedMenu meal={meal} /></section>}
    {cook && !view.noCooking && !meal.completed_at && <DishRequest key={`${date}-${slot}`} householdId={household.id} meal={meal} cook={cook} onSaved={setMeal} />}
    {!view.noCooking && !view.pending && !meal.completed_at && <section className="panel meal-shortages" aria-labelledby="meal-shortages-title"><h3 id="meal-shortages-title">Ingredients to check or buy</h3>{groceryError ? <div role="alert"><p>Could not load ingredient coverage. {groceryError}</p><button onClick={() => setGroceryRefresh((value) => value + 1)}>Retry ingredient check</button></div> : !groceries ? <p role="status">Checking shared pantry and incoming groceries…</p> : <>{needs.length ? <ul>{needs.map((item) => <li key={`${item.ingredient_key}-${item.unit}`}><strong>{item.name || item.ingredient_key}</strong> · {item.remaining_to_buy} {item.unit} uncovered{item.needs_check ? ' · Needs checking' : ''}{item.needs_recheck ? ' · Recheck required' : ''}{item.provisional ? ' · Provisional' : ''}</li>)}</ul> : <p>{groceries.items.some((item) => item.missing_time) ? 'Serving time needed before delivery coverage can be confirmed.' : 'The current plan is covered by confirmed stock, meal checks, or on-time incoming groceries.'}</p>}<button onClick={() => checkIngredients(date, slot)}>{cook ? 'Check ingredients & grocery list' : 'View ingredient grocery list'}</button></>}</section>}
  </section>;
}
