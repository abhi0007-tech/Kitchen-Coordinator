import { useState } from 'react';
import { api } from '../../lib/api.js';
import useKitchenData from '../../lib/useKitchenData.js';
import { householdDate, nextDate, estimateTime } from '../../lib/dates.js';
import { dayLabel } from '../../lib/weeks.js';
import { ingredientState, purchaseState } from '../../lib/cookPresentation.js';
import { rupees } from '../../lib/format.js';
import { newKey } from '../../lib/id.js';
import IngredientChecklist from '../cook-schedule/IngredientChecklist.jsx';
import { ReceiveDelivery } from './Purchases.jsx';

const itemKey = (item) => `${item.ingredient_key}|${item.unit}`;

function RequestGroceries({ household, items, onSaved }) {
  const [costs, setCosts] = useState({}), [selected, setSelected] = useState({}), [eta, setEta] = useState('');
  const [key, setKey] = useState(newKey), [busy, setBusy] = useState(false), [error, setError] = useState('');
  async function send(e) {
    e.preventDefault(); setBusy(true); setError('');
    try {
      await api(`/households/${household.id}/purchases`, { method: 'POST', body: {
        client_key: key, lines: items.filter((i) => selected[itemKey(i)]).map((i) => ({
          ingredient: i.ingredient_key, unit: i.unit, quantity: i.remaining_to_buy,
          actual_cost: costs[itemKey(i)], expected_arrival: eta || null,
        })),
      } });
      setCosts({}); setSelected({}); setKey(newKey()); onSaved('Grocery request saved. Required household approval is shown below.');
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  return <form className="panel grocery-request" onSubmit={send}><fieldset disabled={busy}><legend>Send missing ingredients for approval</legend><p className="hint">Select what to request and enter the quoted or actual line costs. Unknown prices are not estimated. Existing requests are listed below; a new request is separate.</p>
    {items.map((i) => <div className="request-ingredient" key={itemKey(i)}><label className="checkbox"><input type="checkbox" checked={!!selected[itemKey(i)]} onChange={(e) => { setSelected({ ...selected, [itemKey(i)]: e.target.checked }); setKey(newKey()); }} />{i.ingredient} · {i.remaining_to_buy} {i.unit}{i.provisional ? ' · provisional; check stock first' : ''}</label>{selected[itemKey(i)] && <label>Quoted/actual line cost for {i.ingredient} (INR)<input required type="number" min="0" step="0.01" inputMode="decimal" value={costs[itemKey(i)] ?? ''} onChange={(e) => { setCosts({ ...costs, [itemKey(i)]: e.target.value }); setKey(newKey()); }} /></label>}</div>)}
    <label>Expected arrival (optional, {household.timezone})<input type="datetime-local" value={eta} onChange={(e) => { setEta(e.target.value); setKey(newKey()); }} /></label><button className="primary" disabled={!Object.values(selected).some(Boolean)}>{busy ? 'Sending…' : 'Send grocery request'}</button>
    <p className="hint">Spending limits determine whether owner approval is required. For a party purchase tied to an approved party, use the existing party purchase form below.</p>
  </fieldset>{error && <p role="alert" className="error">{error}</p>}</form>;
}

function PurchaseCard({ household, purchase, orders, onSaved, canRecord }) {
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  const status = purchaseState(purchase, orders);
  async function record() {
    setBusy(true); setError('');
    try { await api(`/households/${household.id}/purchases/${purchase.id}/record`, { method: 'POST', body: {} }); onSaved('External purchase recorded once. Incoming coverage updated.'); }
    catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  return <article className="panel purchase-card"><div className="section-heading"><h3>Purchase #{purchase.id}</h3><span className="badge">{status}</span></div><ul>{purchase.payload.lines.map((line, i) => <li key={i}>{line.ingredient} · {line.quantity} {line.unit} · {rupees(line.actual_cost)}</li>)}</ul><p><strong>{purchase.actual_cost === null ? `Requested total ${rupees(purchase.amount)}` : `Actual purchase cost ${rupees(purchase.actual_cost)}`}</strong></p>
    {purchase.approval_required.length > 0 && <p className="hint">{purchase.approval_required.join('; ')}</p>}{purchase.blocking_reasons.length > 0 && <p className="review-message">{purchase.blocking_reasons.join('; ')}</p>}
    {!purchase.committed_at && canRecord && <button className="primary" disabled={busy || purchase.approval_required.length > 0 || purchase.blocking_reasons.length > 0} onClick={record}>{busy ? 'Recording…' : 'Record externally placed purchase'}</button>}
    {!purchase.committed_at && !canRecord && <p className="hint">The assigned purchaser confirms after buying externally.</p>}
    {!purchase.committed_at && <p className="hint">Only after the purchase is placed externally, at these reviewed amounts. Approval does not place an order.</p>}{error && <p className="error" role="alert">{error}</p>}
  </article>;
}

export default function CookGroceries({ household, initialWindow, onWindowChange }) {
  const today = householdDate(household.timezone);
  const [window, setWindow] = useState(initialWindow || { start: today, end: nextDate(today) });
  const [selection, setSelection] = useState(initialWindow?.meal_date ? `${initialWindow.meal_date}/${initialWindow.slot}` : 'all');
  const [notice, setNotice] = useState('');
  const query = `start=${window.start}&end=${window.end}`;
  const plan = useKitchenData(household.id, `/groceries?${query}`), meals = useKitchenData(household.id, `/meals?${query}`);
  const purchases = useKitchenData(household.id, '/purchases'), settings = useKitchenData(household.id, '/settings');
  const focused = useKitchenData(household.id, selection !== 'all' ? `/meals/${selection}/ingredients?${query}` : null);
  const chosenMeal = meals.data?.find((m) => `${m.meal_date}/${m.slot}` === selection);
  const source = selection === 'all' ? plan : focused;
  function refresh(message = '') { if (message) setNotice(message); plan.refresh(); focused.refresh(); purchases.refresh(); meals.refresh(); }
  function change(field, value) { if (value) { const next = { ...window, [field]: value }; setWindow(next); setSelection('all'); onWindowChange(next); } }
  const items = source.data?.items || [], shortages = items.filter((i) => Number(i.remaining_to_buy) > 0 && !i.unit_review && !i.missing_time);
  return <section className="cook-groceries simple-groceries"><header className="home-heading"><div><p className="eyebrow">Buy what the plan needs</p><h1>Grocery requirements</h1><p>One shared list. Stock and incoming deliveries are allocated once.</p></div><button onClick={() => refresh()}>Refresh groceries</button></header>
    <div className="form-grid"><label>From<input type="date" value={window.start} onChange={(e) => change('start', e.target.value)} /></label><label>Through<input type="date" value={window.end} onChange={(e) => change('end', e.target.value)} /></label></div>
    <label>Ingredient checklist<select aria-label="Ingredient checklist" value={selection} onChange={(e) => setSelection(e.target.value)}><option value="all">All meals (combined)</option>{meals.data?.filter((m) => m.menu.length && !m.skipped && !m.completed_at).map((m) => <option key={`${m.meal_date}/${m.slot}`} value={`${m.meal_date}/${m.slot}`}>{dayLabel(m.meal_date)} · {m.slot}</option>)}</select></label>
    {notice && <p className="success" role="status">{notice}</p>}
    {settings.error ? <p className="error" role="alert">Purchaser unavailable. {settings.error} <button onClick={settings.refresh}>Retry purchaser</button></p> : settings.data && <p className="purchaser-note">Assigned purchaser: <strong>{settings.data.grocery_purchaser === 'cook' ? 'Cook' : 'Household'}</strong>. The assigned purchaser confirms buying; the cook confirms receipt.</p>}
    {(source.error || meals.error) ? <p className="error" role="alert">{source.error || meals.error} <button onClick={() => refresh()}>Retry groceries</button></p> : !source.data ? <p role="status">Calculating grocery requirements…</p> : <>
      {!items.length && <section className="panel"><h2>No groceries needed for these meals</h2><p>Skipped, completed and unplanned meals add no ingredient demand.</p></section>}
      {chosenMeal ? <IngredientChecklist household={household} meal={chosenMeal} items={items} onSaved={() => refresh()} /> : <div className="simple-grocery-list">{items.map((i) => <article className="panel ingredient-card" key={itemKey(i)}><div className="section-heading"><h2>{i.ingredient}</h2><span className="badge">{ingredientState(i)}</span></div><strong className="grocery-buy">{i.remaining_to_buy} {i.unit} to buy</strong><p>{i.total_needed} {i.unit} needed · {i.stock_covered} stock · {i.meal_coverage} meal-only check · {i.orders_covered} on-time deliveries</p>{i.provisional && <p className="grocery-note">Provisional · Needs checking before shopping.</p>}{i.unit_review && <p className="error">Incompatible units: review separately.</p>}{i.missing_time && <p className="review-message">Cooking time needed to confirm delivery coverage.</p>}<details><summary>Meals needing this ingredient</summary><ul>{i.allocations.map((a, n) => <li key={n}>{a.meal_date} · {a.slot} · {a.recipe_name}: {a.needed} {i.unit}</li>)}</ul></details>{i.grocery_choices.length > 0 && <p className="hint">{i.grocery_choices.map((r) => `${r.strictness}: ${r.description}`).join(' · ')}</p>}</article>)}</div>}
      {shortages.length > 0 && <RequestGroceries key={JSON.stringify(shortages.map((i) => [itemKey(i), i.remaining_to_buy]))} household={household} items={shortages} onSaved={refresh} />}
      <section className="purchase-status"><h2>Requests & purchase status</h2>{purchases.error ? <p className="error" role="alert">{purchases.error}<button onClick={purchases.refresh}>Retry purchases</button></p> : !purchases.data ? <p role="status">Loading purchase status…</p> : !purchases.data.length ? <p>No grocery requests yet.</p> : purchases.data.map((p) => <PurchaseCard key={`${p.id}-${p.version}-${p.committed_at}`} household={household} purchase={p} orders={plan.data?.orders || []} canRecord={settings.data?.grocery_purchaser === 'cook'} onSaved={refresh} />)}</section>
      <section className="incoming-orders"><h2>Confirm groceries received</h2>{plan.error && <p className="error" role="alert">Incoming groceries unavailable. <button onClick={plan.refresh}>Retry incoming groceries</button></p>}{plan.data?.orders.map((order) => <article className="panel" key={order.id}><div className="section-heading"><h3>{order.ingredient_key}</h3><span className="badge">{Number(order.received_quantity) > 0 && Number(order.outstanding_quantity) === 0 && Number(order.cancelled_quantity) === 0 ? 'Received' : order.status === 'cancelled' ? 'Cancelled' : 'Purchased / incoming'}</span></div><p>{order.expected_arrival ? estimateTime(order.expected_arrival, household.timezone) : 'Arrival time unknown'}{order.timing_status === 'late' ? ' · Late for cooking' : ''}</p><ReceiveDelivery key={`${order.id}-${order.received_quantity}-${order.cancelled_quantity}-${order.pantry_version}`} quick household={household} order={order} onSaved={refresh} /></article>)}</section>
    </>}
  </section>;
}
