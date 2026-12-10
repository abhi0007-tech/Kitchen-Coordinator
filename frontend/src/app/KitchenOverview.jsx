import { useEffect, useState } from 'react';

import { api } from '../lib/api.js';
import { displayTime } from '../lib/dates.js';

const paths = {
  household: [
    ['01', 'Tell your cook the plan', 'Choose a meal, mark who is eating, and add guests or dietary needs.', 'Open meal calendar', 'calendar'],
    ['02', 'See what is cooking', 'Your cook saves the dishes. Everyone sees the same portions and serving times.', 'View cooking schedule', 'schedule'],
    ['03', 'Know what is needed', 'See pantry coverage and a shared grocery list across planned meals.', 'View grocery list', 'groceries'],
  ],
  cook: [
    ['01', 'Start with the meal', 'Check the diners, serving time, and household rules. Then choose your dishes.', 'Open cooking schedule', 'schedule'],
    ['02', 'Check what is on hand', 'Open a planned meal and check its ingredients. Save the usable pantry balance.', 'Find a meal to prepare', 'calendar'],
    ['03', 'Shop for the difference', 'The list accounts for pantry stock and on-time deliveries across meals.', 'View grocery list', 'groceries'],
  ],
};

export default function KitchenOverview({ household, navigate, openMeal }) {
  const [schedule, setSchedule] = useState(null);
  const [error, setError] = useState('');
  const [refresh, setRefresh] = useState(0);
  const cook = household.role === 'cook';
  useEffect(() => {
    const controller = new AbortController(); setSchedule(null); setError('');
    const start = household.demo?.friday;
    api(`/households/${household.id}/schedule${start ? `?start_date=${start}` : ''}`, { signal: controller.signal })
      .then(setSchedule).catch((error) => { if (error.name !== 'AbortError') setError(error.message); });
    return () => controller.abort();
  }, [household.id, household.demo?.friday, refresh]);
  const saved = schedule?.days.flatMap((day) => day.meals).filter((meal) => meal.id && !meal.skipped && !meal.completed_at) || [];
  return <section aria-labelledby="overview-title">
    <div className="overview-intro"><p className="eyebrow">Start here · {cook ? 'Cook' : 'Household'}</p>
      <h2 id="overview-title">{household.demo ? 'Explore at your own pace.' : cook ? 'Your next meal, made manageable.' : 'A shared plan. A calmer kitchen.'}</h2>
      <p className="muted">{household.demo ? 'Use the guided tour above, or open a saved meal below. The navigation also lets you explore every screen directly.' : cook ? 'The household sets the plan. You choose the dishes, check ingredients, and prepare the meal.' : 'Tell your cook who is eating and when. They handle the menu and ingredients. You both stay in sync.'}</p>
    </div>
    {!household.demo && <ol className="journey-cards" aria-label="How your kitchen works">{paths[cook ? 'cook' : 'household'].map(([number, title, description, action, screen]) =>
      <li className="panel journey-card" key={number}><span className="step-number" aria-hidden="true">{number}</span><h3>{title}</h3><p className="muted">{description}</p><button onClick={() => navigate(screen)}>{action}<span aria-hidden="true"> →</span></button></li>)}</ol>}
    <section className="panel upcoming-panel" aria-labelledby="upcoming-title"><div className="section-heading"><div><p className="eyebrow">{household.demo ? 'Your demo scenario' : 'The next two days'}</p><h3 id="upcoming-title">Saved meals to pick up</h3></div><button onClick={() => setRefresh((n) => n + 1)}>Refresh meals</button></div>
      {error && <p className="error" role="alert">{error}</p>}
      {!schedule && !error && <p role="status">Loading your meals…</p>}
      {schedule && !saved.length && <p className="muted">No saved meals to pick up yet. Start in the meal calendar; your household’s usual diners are already there.</p>}
      {saved.map((meal) => <button className="upcoming-meal" key={`${meal.meal_date}-${meal.slot}`} onClick={() => openMeal(meal.meal_date, meal.slot)}><span><strong>{meal.meal_date} · {meal.slot}</strong><span className="hint">{meal.menu.map((dish) => dish.name).join(', ') || 'Menu not chosen yet'}</span></span><span className="upcoming-facts">{meal.portions} diners<span className="hint">{meal.serving_time ? displayTime(meal.serving_time) : 'Set a serving time'}</span></span><span aria-hidden="true">↗</span></button>)}
    </section>
    <div className="overview-tools"><p><strong>Looking for something else?</strong><span className="hint">Set recurring food rules or manage spending and deliveries.</span></p><div className="button-row"><button onClick={() => navigate('preferences')}>Food preferences</button><button onClick={() => navigate('purchases')}>Purchases & deliveries</button></div></div>
  </section>;
}
