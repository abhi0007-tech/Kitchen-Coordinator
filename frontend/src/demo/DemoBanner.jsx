import { useState } from 'react';

import { api } from '../lib/api.js';
import { useDemoProgress } from './useDemoProgress.js';
import './demo.css';

const steps = [
  { label: 'Plan', role: 'household', title: 'Invite eight guests for Saturday dinner', description: 'Open the household request, select “Use Saturday example,” and preview it. Review 12 diners, vegetarian food, 7 PM, and a ₹3,000 budget. Confirm to save.', action: 'Open household request' },
  { label: 'Menu', role: 'cook', title: 'Choose what the cook will prepare', description: 'Add Dal tadka first, then Jeera rice, and save the menu. For 12 diners, look for 600 g dal, 900 g rice, and estimated starts of 5:55 PM and 6:35 PM.', action: 'Open cook’s menu' },
  { label: 'Groceries', role: 'cook', title: 'See why only 250 g rice is missing', description: 'Friday needs 150 g and Saturday needs 900 g. The starting pantry has 500 g rice, with 300 g arriving before Saturday’s cooking time. The shared list should show 250 g to buy.', action: 'Open shared grocery list' },
  { label: 'Revise', role: 'household', title: 'Change the plan. See everything follow.', description: 'Change Saturday’s additional guests from 8 to 6 and save. The menu stays; 10 diners now need 750 g rice, and the shared list drops to 100 g to buy.', action: 'Edit Saturday guests' },
];

function readStep(key) {
  try { const value = Number(sessionStorage.getItem(key)); return Number.isInteger(value) && value >= 0 && value < steps.length ? value : 0; }
  catch { return 0; }
}

export default function DemoBanner({ household, onRoleChange, openMeal, openGroceries, openWeekly, screen }) {
  const storageKey = `kitchen-demo-step-${household.id}`;
  const [step, setStep] = useState(() => readStep(storageKey));
  const [expanded, setExpanded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const progress = useDemoProgress(household, screen);
  if (!household.demo) return null;
  const { friday, saturday } = household.demo;
  const current = steps[step];
  const meal = progress.meal;
  const riceDish = meal?.menu.find((dish) => dish.name.toLowerCase() === 'jeera rice');
  const riceQuantity = riceDish?.ingredients.find((item) => item.name.toLowerCase() === 'uncooked rice');
  function selectStep(index) {
    setStep(index); setExpanded(true);
    try { sessionStorage.setItem(storageKey, String(index)); } catch { /* Guide navigation still works without storage. */ }
  }
  async function switchRole(role, destination) {
    if (busy) return;
    setBusy(true); setError('');
    try {
      if (role !== household.role) onRoleChange(await api('/demo/role', { method: 'POST', body: { role } }));
      if (destination) { setExpanded(false); destination(); }
    }
    catch (error) { setError(error.message); }
    finally { setBusy(false); }
  }
  function openStep() {
    switchRole(current.role, () => step === 2 ? openGroceries({ start: friday, end: saturday }) : openMeal(saturday, 'dinner'));
  }
  return <section className="demo-guide" aria-label="Your isolated demo">
    <div className="demo-guide-toolbar"><div><span className="demo-label">Guided demo</span><span className="hint">Your own four-person kitchen · edits stay saved</span></div>
      <div className="demo-role-switch" aria-label="Demo role"><button disabled={busy} aria-pressed={household.role === 'household'} onClick={() => switchRole('household')}>Household</button><button disabled={busy} aria-pressed={household.role === 'cook'} onClick={() => switchRole('cook')}>Cook</button></div>
      <button className="demo-guide-toggle" aria-expanded={expanded} aria-controls={`demo-guide-${household.id}`} onClick={() => setExpanded(!expanded)}>{expanded ? 'Hide walkthrough' : `Show walkthrough · ${step + 1}/4`}</button>
    </div>
    {expanded && <div className="demo-guide-body" id={`demo-guide-${household.id}`}>
      <p className="eyebrow">A four-step project tour</p><h2>One dinner. Both sides of the kitchen.</h2>
      <p className="muted">Follow one change from household request to scaled recipes and a shared shopping list. You make each change yourself.</p>
      <button className="text-button" onClick={() => { setExpanded(false); openWeekly(); }}>View weekly menu</button>
      <p className="demo-dates">Friday <strong>{friday}</strong> → Saturday <strong>{saturday}</strong> · {household.timezone}</p>
      <nav className="demo-step-tabs" aria-label="Demo walkthrough steps">{steps.map((item, index) => <button key={item.label} disabled={busy} aria-current={step === index ? 'step' : undefined} onClick={() => selectStep(index)}><span aria-hidden="true">{index + 1}</span>{item.label}</button>)}</nav>
      <div className="demo-current-step"><p className="eyebrow">Step {step + 1} of 4 · {current.role === 'cook' ? 'Cook' : 'Household'}</p><h3>{current.title}</h3><p>{current.description}</p>
        <div className="button-row"><button className="primary" disabled={busy} onClick={openStep}>{busy ? 'Opening…' : current.action}<span aria-hidden="true"> →</span></button>{step === 3 && <button onClick={() => { setExpanded(false); openGroceries({ start: friday, end: saturday }); }}>View revised grocery list</button>}{step < 3 && <button disabled={busy} onClick={() => selectStep(step + 1)}>Next step</button>}{step > 0 && <button disabled={busy} onClick={() => selectStep(step - 1)}>Previous step</button>}</div>
      </div>
      <details className="demo-about"><summary>What is set up for this demo?</summary><p>Four diners: Anita, Rahul, Meera, and Arjun. Priya is their cook. Friday dinner starts with two diners and Jeera rice. Pantry and delivery records are seeded for the grocery example.</p><p>The demo uses labelled sample assistant responses. LangGraph prepares the request; FastAPI checks permissions, scales recipes, and calculates shortages. Previews do not change the plan until you confirm. Purchases happen externally and require the existing approval flow.</p><p>Dates in demo messages use the scenario’s Thursday. The regular calendar and “Use household today” keep the actual date. This demo session lasts seven days.</p><div className="button-row"><button onClick={() => { setExpanded(false); openMeal(friday, 'dinner'); }}>Inspect Friday dinner</button><button onClick={() => { setExpanded(false); openMeal(saturday, 'dinner'); }}>Saturday dinner</button></div></details>
    </div>}
    {(expanded || !['today', 'weekly'].includes(screen)) && <div className="demo-saved-state" aria-busy={progress.loading}><span className="hint">Saved Saturday · {progress.loading ? 'Checking…' : 'live kitchen data'}</span>
      {meal && <dl className="demo-results"><div><dt>Diners</dt><dd>{meal.portions}</dd></div><div><dt>Menu</dt><dd>{meal.menu.map((dish) => dish.name).join(' + ') || 'Not chosen yet'}</dd></div><div><dt>Saturday rice</dt><dd>{riceQuantity ? `${riceQuantity.quantity} ${riceQuantity.unit}` : 'Choose rice first'}</dd></div><div><dt>Shared rice to buy</dt><dd>{progress.rice ? `${progress.rice.remaining_to_buy} ${progress.rice.unit}${progress.rice.provisional ? ' · provisional' : ''}` : 'No rice demand'}</dd></div></dl>}
      {progress.error && <p className="error" role="alert">Could not refresh the demo summary. {progress.error}</p>}<button className="text-button" disabled={progress.loading || busy} onClick={progress.refresh}>Check saved progress</button>
    </div>}
    {error && <p role="alert" className="error">{error}</p>}
  </section>;
}
