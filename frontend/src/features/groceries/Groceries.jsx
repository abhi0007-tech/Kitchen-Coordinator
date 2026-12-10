import { useEffect, useState } from 'react';

import { householdDate, nextDate, estimateTime, localInput } from '../../lib/dates.js';
import { newKey } from '../../lib/id.js';
import { RuleList } from '../meal-planning/RuleList.jsx';
import PantryCheck from '../pantry/PantryCheck.jsx';
import { api } from '../../lib/api.js';
import AssistantPanel from '../assistant/AssistantPanel.jsx';
import Disclosure from '../../components/Disclosure.jsx';

export default function Groceries({ household, focus, initialWindow, openGroceries, openPurchases, onWindowChange }) {
  const today = householdDate(household.timezone);
  const [window, setWindow] = useState(initialWindow || { start: focus?.date || today, end: nextDate(focus?.date || today) });
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [refresh, setRefresh] = useState(0);
  const canEdit = household.role === 'cook';
  useEffect(() => {
    if (initialWindow) setWindow(initialWindow);
  }, [initialWindow?.start, initialWindow?.end]);
  useEffect(() => {
    const controller = new AbortController(); setData(null); setError('');
    const suffix = focus ? `/meals/${focus.date}/${focus.slot}/ingredients` : '/groceries';
    api(`/households/${household.id}${suffix}?start=${window.start}&end=${window.end}`, { signal: controller.signal })
      .then(setData).catch((error) => { if (error.name !== 'AbortError') setError(error.message); });
    return () => controller.abort();
  }, [household.id, focus?.date, focus?.slot, window.start, window.end, refresh]);
  function changeWindow(key, value) {
    if (!value) return;
    const next = { ...window, [key]: value }; setWindow(next); onWindowChange(next); setNotice('');
  }
  function saved(message) { setNotice(message); setRefresh((value) => value + 1); }
  return <section aria-labelledby="groceries-title">
    <div className="section-heading"><div><p className="eyebrow">{focus ? 'Check what is on hand' : 'Buy what is missing'}</p><h2 id="groceries-title">{focus ? 'Check ingredients' : 'Grocery list'}</h2><p className="muted">{focus ? `${focus.date} · ${focus.slot} · Check the usable quantity of each ingredient, then open the grocery list.` : 'Needed minus pantry stock and on-time orders. One list for the meals below.'}</p></div>
      <div className="button-row">{focus && <button className="primary" onClick={() => openGroceries(window)}>Open grocery list</button>}<button onClick={() => setRefresh((value) => value + 1)}>Recalculate</button></div>
    </div>
    {canEdit && <Disclosure title="Update pantry with a message" hint="Optional · say what you measured, then review and confirm."><AssistantPanel household={household} context={{ surface: 'pantry', meal_date: focus?.date || window.start, slot: focus?.slot || null }} onApplied={() => saved('Assistant changes saved. Shared ingredient coverage recalculated.')} /></Disclosure>}
    <Disclosure title={`Meals included · ${window.start} to ${window.end}`} hint="Change the dates"><div className="planning-window"><label>Planning from<input type="date" value={window.start} onChange={(event) => changeWindow('start', event.target.value)} /></label><label>Through<input type="date" value={window.end} onChange={(event) => changeWindow('end', event.target.value)} /></label><p className="hint">Earlier meals get first use of shared stock and on-time orders. Viewing this list does not consume pantry stock.</p></div></Disclosure>
    {notice && <p role="status" className="success">{notice}</p>}
    {error && <p role="alert" className="error">{error} <button onClick={() => setRefresh((value) => value + 1)}>Retry</button></p>}
    {!data && !error && <p role="status">Checking the shared ingredient plan…</p>}
    {data && <>
      {data.allocation_start < window.start && <p className="hint">Stock and incoming supplies are allocated from {data.allocation_start}. Earlier unfinished meals keep their place even outside this view.</p>}
      {focus && <p className="hint">{data.meal.portions} portions · {data.meal.skipped ? 'Skipped — no ingredient demand.' : data.meal.menu.map((recipe) => recipe.name).join(', ') || 'Choose dishes first.'} Times use {data.timezone}.</p>}
      {!canEdit && <p className="hint">Shared view. Your assigned cook manages pantry checks and records already-placed external orders.</p>}
      {data.items.length === 0 && <p className="panel">{data.meal?.completed_at ? 'This meal is completed. Its ingredients no longer contribute to grocery demand.' : data.meal?.skipped ? 'This meal is skipped. No ingredients are allocated.' : 'No planned ingredient demand in this selection. Choose dishes in the meal calendar.'}</p>}
      {data.items.length > 0 && <div className="grocery-overview" aria-label="Grocery overview"><span><strong>{data.items.filter((item) => Number(item.remaining_to_buy) > 0).length}</strong> ingredients to buy</span><span><strong>{data.items.filter((item) => item.needs_check).length}</strong> need a pantry check</span><span>Quantities below are calculated from saved meals.</span></div>}
      <div className="ingredient-grid">{data.items.map((ingredient) => <IngredientCard key={`${ingredient.ingredient_key}-${ingredient.unit}`} item={ingredient} householdId={household.id} timezone={data.timezone} canEdit={canEdit} checking={!!focus} onSaved={saved} />)}</div>
      {!focus && data.notices.length > 0 && <details className="panel unplanned-meals"><summary>Meals still needing dishes ({data.notices.length})</summary><ul>{data.notices.map((meal) => <li key={`${meal.meal_date}-${meal.slot}`}>{meal.meal_date} · {meal.slot} — Choose dishes</li>)}</ul></details>}
      <div className="next-action"><div><strong>Ready for the next step?</strong><p className="hint">Review spending, record purchases made elsewhere, or receive a delivery.</p></div><button className="primary" onClick={() => openPurchases(window)}>Purchases & deliveries</button></div>
      <Disclosure title="Incoming orders & delivery timing" hint={`${data.orders.length} saved order lines · inspect quantities or correct an ETA`} defaultOpen={data.orders.some((order) => ['late', 'eta_unknown', 'deadline_missing', 'unit_review'].includes(order.timing_status))}><ExternalOrders household={household} orders={data.orders} items={data.items} onSaved={saved} /></Disclosure>
    </>}
  </section>;
}

function IngredientCard({ item, householdId, timezone, canEdit, checking, onSaved }) {
  return <article className="panel ingredient-card">
    <div className="section-heading"><h3>{item.ingredient}</h3><div className="button-row">{item.needs_check && <span className="badge review">Needs checking</span>}{!item.needs_check && item.pantry?.quantity === '0' && <span className="badge">Checked and empty</span>}</div></div>
    <dl className="ingredient-metrics">{[
      ['Needed', item.total_needed], ['Covered by stock', item.stock_covered], ['On-time orders', item.orders_covered], ...(Number(item.meal_coverage) > 0 ? [['Meal-only coverage', item.meal_coverage]] : []),
      [item.provisional ? 'To buy · provisional' : 'Remaining to buy', item.remaining_to_buy],
    ].map(([label, quantity]) => <div key={label}><dt>{label}</dt><dd>{quantity} <span>{item.unit}</span></dd></div>)}</dl>
    {item.needs_recheck && <p className="review-message">Meal-only coverage needs rechecking after a changed requirement or pantry observation. No unmeasured leftovers are assumed.</p>}{item.coverage_checks?.map((check, index) => <p className="hint" key={index}>{check.meal_date} {check.slot}: {check.quantity} {check.unit} | {check.status.replaceAll('_', ' ')} | Checked {estimateTime(check.checked_at, timezone)}</p>)}{item.unit_review && <p className="review-message">Unit review needed. Incompatible units are kept separate; no weight-to-volume or cup conversion is assumed.</p>}
    {item.missing_time && <p className="review-message">Serving time needed. Delivery coverage is unconfirmed for dishes without a scheduled start.</p>}
    <p className="hint">Recorded usable on hand: <strong>{item.pantry?.state === 'confirmed' ? `${item.pantry.quantity} ${item.unit}` : 'Unknown — needs checking'}</strong><br />Last checked: {item.pantry?.checked_at ? estimateTime(item.pantry.checked_at, timezone) : 'Not yet checked'}</p>
    {item.planning_totals && <p className="hint">Across the shared window: {item.planning_totals.total_needed} {item.unit} needed, {item.planning_totals.stock_covered} from stock, {item.planning_totals.orders_covered} from on-time orders, {item.planning_totals.remaining_to_buy} to buy.</p>}
    {item.provisional && <p className="hint">Needs checking: the amount to buy is provisional until stock is confirmed.</p>}
    {canEdit && (checking ? <PantryCheck item={item} householdId={householdId} onSaved={onSaved} /> : <Disclosure title="Update pantry check"><PantryCheck item={item} householdId={householdId} onSaved={onSaved} /></Disclosure>)}
    <details className="ingredient-contributors"><summary>Which dishes need it, and when?</summary><ul>{item.allocations.map((allocation, index) => <li key={index}><strong>{allocation.meal_date} · {allocation.slot} · {allocation.recipe_name}</strong><br />{allocation.needed} {item.unit} needed by {allocation.deadline ? estimateTime(allocation.deadline, timezone) : 'Start time needed'}<br /><span className="hint">{allocation.stock_covered} {item.unit} stock · {allocation.orders_covered} {item.unit} incoming · {allocation.remaining_to_buy} {item.unit} to buy</span></li>)}</ul></details>
    {item.grocery_choices.length > 0 && <details className="grocery-choices"><summary>Applicable meal grocery choices</summary><RuleList rules={item.grocery_choices} /></details>}
  </article>;
}

const TIMING = { late: 'Late delivery', eta_unknown: 'ETA unknown', deadline_missing: 'Cooking time needed', unit_review: 'Unit review', not_needed: 'Not needed in this window', cancelled: 'Cancelled', on_time: 'Eligible by deadline' };
function ExternalOrders({ household, orders, items, onSaved }) {
  const [editing, setEditing] = useState(null);
  const blank = () => ({ client_key: newKey(), ingredient: '', outstanding_quantity: '', unit: 'g', expected_arrival: '', status: 'outstanding' });
  const [draft, setDraft] = useState(blank);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [stale, setStale] = useState(false);
  const canEdit = household.role === 'cook';
  function change(key, value) { setDraft((current) => ({ ...current, [key]: value })); }
  function edit(order) { setEditing(order.id); setDraft({ ...order, ingredient: order.ingredient_key, expected_arrival: localInput(order.expected_arrival, household.timezone) }); setError(''); setStale(false); }
  async function save(event) {
    event.preventDefault(); setBusy(true); setError('');
    try {
      const body = { client_key: draft.client_key, ingredient: draft.ingredient, unit: draft.unit,
        expected_version: draft.version,
        outstanding_quantity: draft.outstanding_quantity, expected_arrival: draft.expected_arrival || null, status: draft.status };
      await api(`/households/${household.id}/orders${editing ? `/${editing}` : ''}`, { method: editing ? 'PUT' : 'POST', body });
      setEditing(null); setDraft(blank()); onSaved('Already-placed external order line saved. Incoming quantities recalculated.');
    } catch (error) { setError(error.message); setStale(error.status === 409); } finally { setBusy(false); }
  }
  function renderOrders(rows) {
    return rows.length > 0 ? <ul className="external-orders">{rows.map((order) => <li key={order.id}>
      <div className="section-heading"><strong>{order.ingredient_key} · {order.outstanding_quantity} {order.unit}</strong><span className={`badge ${order.timing_status === 'on_time' ? '' : 'review'}`}>{TIMING[order.timing_status]}</span></div>
      <p>Expected: {order.expected_arrival ? estimateTime(order.expected_arrival, household.timezone) : 'Unknown ETA'}</p>
      <p className="hint">Allocated in this plan: {order.allocated_quantity} {order.unit}. These are incoming quantities, separate from physical stock.</p>
      {order.late_for.length > 0 && <details><summary>Meals this delivery is too late for</summary><ul>{order.late_for.map((meal, index) => <li key={index}>{meal.meal_date} · {meal.slot} · {meal.recipe_name} — needed {estimateTime(meal.deadline, household.timezone)}</li>)}</ul></details>}
      {canEdit && <button type="button" disabled={busy} onClick={() => edit(order)}>Correct quantity / ETA</button>}
    </li>)}</ul> : <p className="muted">No order lines in this group.</p>;
  }
  return <section className="external-order-section panel">
    <h3>Already placed external orders</h3><p className="muted">Record only outstanding quantities from orders already placed elsewhere. Use Purchases & deliveries to record a new purchase, approve spending, or receive groceries.</p>
    <h4>Late or unconfirmed incoming quantities</h4>{renderOrders(orders.filter((order) => ['late', 'eta_unknown', 'deadline_missing', 'unit_review'].includes(order.timing_status)))}
    <details open={orders.some((order) => order.timing_status === 'on_time')}><summary>On-time, unused, and cancelled lines</summary>{renderOrders(orders.filter((order) => !['late', 'eta_unknown', 'deadline_missing', 'unit_review'].includes(order.timing_status)))}</details>
    {canEdit && editing && <form className="order-form" onSubmit={save}><fieldset disabled={busy}>
      <legend>{editing ? 'Correct an existing line' : 'Record an already-placed order line'}</legend>
      <label>Ingredient<input list="grocery-ingredient-options" required maxLength={100} value={draft.ingredient} onChange={(event) => change('ingredient', event.target.value)} /></label>
      <datalist id="grocery-ingredient-options">{[...new Set(items.map((item) => item.ingredient_key))].map((name) => <option key={name} value={name} />)}</datalist>
      <div className="form-grid"><label>Outstanding quantity<input type="number" min="0" step="any" required value={draft.outstanding_quantity} onChange={(event) => change('outstanding_quantity', event.target.value)} /></label><label>Unit<input required maxLength={32} value={draft.unit} onChange={(event) => change('unit', event.target.value)} /></label></div>
      <label>Expected arrival (optional, {household.timezone})<input type="datetime-local" value={draft.expected_arrival} onChange={(event) => change('expected_arrival', event.target.value)} /></label>
      <label>Order line status<select value={draft.status} onChange={(event) => change('status', event.target.value)}><option value="outstanding">Outstanding</option><option value="cancelled">Cancelled</option></select></label>
      {error && <p role="alert" className="error">{error}</p>}
      {stale && <button type="button" onClick={() => { setEditing(null); onSaved('Reloaded the current orders. Review the line before editing.'); }}>Reload orders</button>}
      <div className="button-row"><button className="primary" disabled={busy}>{busy ? 'Saving…' : editing ? 'Save correction' : 'Record external order'}</button>{editing && <button type="button" onClick={() => { setEditing(null); setDraft(blank()); setError(''); }}>Cancel edit</button>}</div>
    </fieldset></form>}
  </section>;
}
