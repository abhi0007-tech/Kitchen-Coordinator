import { useEffect, useState } from 'react';

import { householdDate, nextDate, estimateTime } from '../../lib/dates.js';
import { newKey } from '../../lib/id.js';
import { rupees } from '../../lib/format.js';
import { api } from '../../lib/api.js';

export function ReceiveDelivery({ household, order, onSaved, quick = false }) {
  const [quantity, setQuantity] = useState(quick ? order.outstanding_quantity : ''), [remainder, setRemainder] = useState('expected');
  const [eta, setEta] = useState(''), [key, setKey] = useState(newKey), [error, setError] = useState(''), [busy, setBusy] = useState(false);
  const [balance, setBalance] = useState('');
  async function checkBalance(e) {
    e.preventDefault(); setBusy(true); setError('');
    try {
      await api(`/households/${household.id}/pantry`, { method: 'PUT', body: {
        ingredient: order.ingredient_key, unit: order.unit, state: 'confirmed', quantity: balance,
        expected_version: order.pantry_version,
      } });
      onSaved('Current on-hand balance saved. You can now confirm the delivery.');
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  function changed(setter, value) { setter(value); setKey(newKey()); }
  async function receive(e) {
    e.preventDefault(); setBusy(true); setError('');
    try {
      await api(`/households/${household.id}/orders/${order.id}/receipts`, { method: 'POST', body: {
        client_key: key, quantity, remainder, expected_arrival: eta || null,
      } });
      setQuantity(''); setKey(newKey()); onSaved('Delivery saved. Pantry and outstanding quantities updated together.');
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  return <div className="delivery-line"><p>Ordered {order.ordered_quantity} · Received {order.received_quantity} · Outstanding {order.outstanding_quantity} · Cancelled {order.cancelled_quantity} {order.unit}</p>
    {household.role === 'cook' && Number(order.outstanding_quantity) > 0 && order.status !== 'cancelled' && <details><summary>Check current pantry balance before receiving</summary><form onSubmit={checkBalance}><fieldset disabled={busy}><label>Usable stock before this delivery ({order.unit})<input type="number" required min="0" step="any" value={balance} onChange={(e) => setBalance(e.target.value)} /></label><p className="hint">Use a fresh physical check, including zero if empty. This replaces the balance, so it also works for an ingredient removed from the meal plan.</p><button>Save on-hand check</button></fieldset></form></details>}
    {Number(order.outstanding_quantity) > 0 && order.status !== 'cancelled' && <form onSubmit={receive}><fieldset disabled={busy}>
      <label>Quantity received now ({order.unit})<input type="number" min="0" max={order.outstanding_quantity} step="any" required value={quantity} onChange={(e) => changed(setQuantity, e.target.value)} /></label>
      {(!quick || Number(quantity) < Number(order.outstanding_quantity)) && <><label>Rest of delivery<select aria-label="Rest of delivery" value={remainder} onChange={(e) => changed(setRemainder, e.target.value)}><option value="expected">Still expected</option><option value="delayed">Delayed</option><option value="cancelled">Cancel remaining quantity</option></select></label>
      <label>Updated ETA (optional, {household.timezone})<input type="datetime-local" value={eta} onChange={(e) => changed(setEta, e.target.value)} /></label></>}
      <p className="hint">Enter 0 to cancel only the remainder. A delayed line without an ETA has no confirmed delivery coverage. Confirm the existing pantry balance before receiving.</p>
      <button>Confirm delivery</button>{error && <p className="error" role="alert">{error}</p>}
    </fieldset></form>}{error && <p className="error" role="alert">{error}</p>}
  </div>;
}

export default function Purchases({ household, initialWindow }) {
  const today = householdDate(household.timezone);
  const [window, setWindow] = useState(initialWindow || { start: today, end: nextDate(today) });
  const [purchases, setPurchases] = useState([]), [orders, setOrders] = useState([]), [items, setItems] = useState([]), [parties, setParties] = useState([]);
  const [purchaser, setPurchaser] = useState(null);
  const [limits, setLimits] = useState(null), [draftLimits, setDraftLimits] = useState(null);
  const [selected, setSelected] = useState({}), [mealId, setMealId] = useState(''), [key, setKey] = useState(newKey);
  const [refresh, setRefresh] = useState(0), [busy, setBusy] = useState(false), [error, setError] = useState(''), [notice, setNotice] = useState('');
  const base = `/households/${household.id}`, cook = household.role === 'cook';
  useEffect(() => {
    let active = true;
    Promise.all([api(base + '/purchases'), api(base + '/spending'), api(`${base}/groceries?start=${window.start}&end=${window.end}`), api(`${base}/meals?start=${window.start}&end=${window.end}`), api(base + "/settings")])
      .then(([rows, spending, groceries, meals, settings]) => {
        if (!active) return;
        setPurchaser(settings.grocery_purchaser); setPurchases(rows); setLimits(spending); setDraftLimits({ per_order_limit: spending.per_order_limit, weekly_limit: spending.weekly_limit });
        setOrders(groceries.orders); setItems(groceries.items.filter((item) => Number(item.remaining_to_buy) > 0)); setParties(meals.filter((meal) => meal.is_party && !meal.completed_at && !meal.skipped));
      }).catch((e) => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [base, refresh, window.start, window.end]);
  async function action(path, body, message, method = 'POST') {
    setBusy(true); setError(''); setNotice('');
    try { const value = await api(base + path, { method, body }); setNotice(message); setRefresh((v) => v + 1); return value; }
    catch (e) { setError(e.message); return null; } finally { setBusy(false); }
  }
  function editLine(id, field, value) { setKey(newKey()); setSelected((rows) => ({ ...rows, [id]: { ...rows[id], [field]: value } })); }
  async function propose(e) {
    e.preventDefault();
    const lines = Object.values(selected).filter((line) => line.enabled).map(({ enabled, ...line }) => ({ ...line, expected_arrival: line.expected_arrival || null }));
    const result = await action('/purchases', { client_key: key, meal_id: mealId ? Number(mealId) : null, lines }, 'Proposal saved. Check the limits below before recording the external purchase.');
    if (result) { setSelected({}); setKey(newKey()); }
  }
  function saved(message) { setNotice(message); setRefresh((v) => v + 1); }
  return <section><div className="section-heading"><div><h2>Purchases & deliveries</h2><p className="muted">Approve spending, record purchases placed elsewhere, and receive groceries.</p></div><button disabled={busy} onClick={() => setRefresh((v) => v + 1)}>Refresh purchases</button></div>
    {error && <p className="error" role="alert">{error}</p>}{notice && <p className="success" role="status">{notice}</p>}
    {limits && <section className="panel"><h3>Household spending · INR</h3><p>Per order {rupees(limits.per_order_limit)} · Weekly {rupees(limits.weekly_limit)} · Committed this week {rupees(limits.committed_this_week)}</p><p className="hint">Monday–Sunday in {household.timezone}. Recorded costs count once, including approved exceptions. Initial zero limits require owner approval.</p>
      {limits.unpriced_legacy_lines > 0 && <p className="review-message">{limits.unpriced_legacy_lines} existing order line(s) have unknown historical costs. The committed total includes priced purchases only; new purchases require owner review because the weekly history is incomplete.</p>}
      {!cook && <form onSubmit={(e) => { e.preventDefault(); action('/spending', draftLimits, 'Spending limits saved.', 'PUT'); }}><fieldset disabled={busy}><div className="form-grid">{['per_order_limit', 'weekly_limit'].map((field) => <label key={field}>{field.replaceAll('_', ' ')} (INR)<input required type="number" min="0" step="0.01" value={draftLimits[field]} onChange={(e) => setDraftLimits((v) => ({ ...v, [field]: e.target.value }))} /></label>)}</div><button>Save spending limits</button></fieldset></form>}
    </section>}
    <div className="planning-window panel"><label>Shortages from<input type="date" value={window.start} onChange={(e) => { if (e.target.value) { setWindow((w) => ({ ...w, start: e.target.value })); setSelected({}); } }} /></label><label>Through<input type="date" value={window.end} onChange={(e) => { if (e.target.value) { setWindow((w) => ({ ...w, end: e.target.value })); setSelected({}); } }} /></label></div>
    {cook && <form className="panel" onSubmit={propose}><fieldset disabled={busy}><legend>Turn selected shortages into a purchase proposal</legend>
      <label>Spending purpose<select value={mealId} onChange={(e) => { setMealId(e.target.value); setKey(newKey()); }}><option value="">Routine household purchase</option>{parties.map((meal) => <option value={meal.id} key={meal.id}>{meal.meal_date} {meal.slot} party · {meal.portions} people</option>)}</select></label>
      {items.map((item) => {
        const id = `${item.ingredient_key}:${item.unit}`, line = selected[id];
        return <div className="purchase-choice" key={id}><label className="checkbox"><input type="checkbox" checked={line?.enabled || false} onChange={(e) => { setKey(newKey()); setSelected((rows) => ({ ...rows, [id]: { ingredient: item.ingredient_key, unit: item.unit, quantity: item.remaining_to_buy, actual_cost: '', expected_arrival: '', ...rows[id], enabled: e.target.checked } })); }} />{item.ingredient} · {item.remaining_to_buy} {item.unit} to buy{item.provisional ? ' (provisional; check pantry)' : ''}</label>
          {line?.enabled && <div className="form-grid"><label>Quantity ({item.unit})<input required type="number" min="0.000000001" step="any" value={line.quantity} onChange={(e) => editLine(id, 'quantity', e.target.value)} /></label><label>Actual external line cost (INR)<input required type="number" min="0" step="0.01" value={line.actual_cost} onChange={(e) => editLine(id, 'actual_cost', e.target.value)} /></label><label>Expected arrival ({household.timezone})<input type="datetime-local" value={line.expected_arrival} onChange={(e) => editLine(id, 'expected_arrival', e.target.value)} /></label></div>}
        </div>;
      })}
      {!items.length && <p>No shortages in this window. Choose dates with planned meals.</p>}
      <p className="hint">Approval authorizes this exact amount. Record only after placing the purchase externally. Incoming quantities appear when recorded. For in-store groceries, confirm the full delivery below immediately.</p><button className="primary" disabled={!Object.values(selected).some((line) => line.enabled)}>Check limits & save proposal</button>
    </fieldset></form>}
    <h3>Proposals & purchase history</h3>{purchases.length === 0 && <p>No purchases recorded.</p>}
    {purchases.map((purchase) => <article className="panel" key={purchase.id}><h4>Purchase #{purchase.id} · {rupees(purchase.amount)} · {purchase.status}</h4>
      <p>{purchase.payload.meal_id ? 'Party purchase' : 'Routine purchase'} · Proposed {rupees(purchase.proposed_amount)} · Owner-approved {purchase.approved_amount === null ? 'No exception' : rupees(purchase.approved_amount)} · Actual recorded cost {purchase.actual_cost === null ? 'Not recorded yet' : rupees(purchase.actual_cost)}</p>
      <ul>{purchase.payload.lines.map((line, i) => <li key={i}>{line.ingredient}: {line.quantity} {line.unit} · actual cost {rupees(line.actual_cost)}</li>)}</ul>
      {purchase.approval_required.length > 0 && <p className="review-message">Owner approval required: {purchase.approval_required.join('; ')}</p>}
      {purchase.blocking_reasons.length > 0 && <p className="review-message">{purchase.blocking_reasons.join('; ')}. Revise the party and create a new proposal.</p>}
      {!purchase.committed_at && <div className="button-row">{!cook && <button disabled={busy || purchase.blocking_reasons.length > 0} onClick={() => action(`/purchases/${purchase.id}/approve`, { version: purchase.version }, 'Purchase spending approved.')}>Approve this purchase amount</button>}{household.role === purchaser && <button className="primary" disabled={busy || purchase.blocking_reasons.length > 0 || purchase.approval_required.length > 0} onClick={() => action(`/purchases/${purchase.id}/record`, {}, 'External purchase recorded once. Incoming coverage updated.')}>Record externally placed purchase</button>}</div>}
    </article>)}
    <h3>Receive order lines</h3>{orders.map((order) => <article className="panel" key={order.id}><h4>{order.ingredient_key} · {order.purchase_id ? `Purchase #${order.purchase_id}` : 'Existing Phase 4 order'}</h4><p>ETA: {order.expected_arrival ? estimateTime(order.expected_arrival, household.timezone) : 'Unknown'} · Cost {order.actual_cost === null ? 'Not recorded (legacy order)' : rupees(order.actual_cost)}</p><ReceiveDelivery key={`${order.id}-${order.received_quantity}-${order.cancelled_quantity}-${order.pantry_version}`} household={household} order={order} onSaved={saved} /></article>)}
  </section>;
}
