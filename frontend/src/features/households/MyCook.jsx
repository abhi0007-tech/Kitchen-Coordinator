import { useEffect, useState } from 'react';
import { api } from '../../lib/api.js';
import { rupees } from '../../lib/format.js';
import { estimateTime, householdDate } from '../../lib/dates.js';
import { moveDays } from '../../lib/weeks.js';
import PartyReview from '../meal-planning/PartyReview.jsx';

export function useCookOverview(household) {
  const [data, setData] = useState(null), [error, setError] = useState(''), [revision, setRevision] = useState(0);
  useEffect(() => {
    const controller = new AbortController(); let active = true;
    async function load() {
      try {
        const base = `/households/${household.id}`;
        const start = household.demo?.friday || householdDate(household.timezone);
        const [settings, purchases, orders, meals] = await Promise.all(['/settings', '/purchases', '/orders', `/meals?start=${start}&end=${moveDays(start, 14)}`].map((path) => api(base + path, { signal: controller.signal })));
        if (active) { setData({ settings, purchases, orders, parties: meals.filter((m) => m.is_party && !m.skipped && !m.completed_at) }); setError(''); }
      } catch (e) { if (active && e.name !== 'AbortError') setError(e.message); }
    }
    load(); const changed = (e) => { if (e.detail.householdId === household.id) load(); };
    const timer = setInterval(() => { if (!document.hidden) load(); }, 20000);
    window.addEventListener('focus', load); window.addEventListener('kitchen-data-saved', changed);
    return () => { active = false; controller.abort(); clearInterval(timer); window.removeEventListener('focus', load); window.removeEventListener('kitchen-data-saved', changed); };
  }, [household.id, revision]);
  return { data, error, retry: () => setRevision((n) => n + 1), pending: data?.purchases.filter((p) => !p.committed_at && p.approval_required.length > 0) || [] };
}

export function GroceryApprovalNotice({ household, openCook }) {
  const { data, error, retry, pending } = useCookOverview(household);
  if (error) return <div className="approval-notice" role="alert">Grocery approvals could not load. <button onClick={retry}>Retry approvals</button></div>;
  if (!data || !pending.length) return null;
  return <div className="approval-notice"><div><strong>{pending.length} grocery {pending.length === 1 ? 'purchase needs' : 'purchases need'} approval</strong><p>Your cook is waiting for your review.</p></div><button onClick={openCook}>Review groceries</button></div>;
}

export default function MyCook({ household }) {
  const { data, error, retry, pending } = useCookOverview(household);
  const [busy, setBusy] = useState(false), [actionError, setActionError] = useState(''), [notice, setNotice] = useState('');
  async function approve(purchase) {
    setBusy(true); setActionError('');
    try { await api(`/households/${household.id}/purchases/${purchase.id}/approve`, { method: 'POST', body: { version: purchase.version } }); setNotice('Grocery purchase approved. The assigned purchaser can confirm once placed.'); retry(); }
    catch (e) { setActionError(e.message); } finally { setBusy(false); }
  }
  async function record(purchase) {
    setBusy(true); setActionError('');
    try { await api(`/households/${household.id}/purchases/${purchase.id}/record`, { method: 'POST', body: {} }); setNotice('External purchase recorded. Your cook can confirm receipt.'); retry(); }
    catch (e) { setActionError(e.message); } finally { setBusy(false); }
  }
  return <section className="my-cook"><header className="page-heading"><div><p className="eyebrow">The people behind your meals</p><h1>My Cook</h1><p className="muted">Stay connected. Review groceries and track purchases.</p></div></header>
    {(error || actionError) && <p role="alert" className="error">{error || actionError} <button onClick={retry}>Refresh cook details</button></p>}{notice && <p role="status" className="success">{notice}</p>}
    {!data && !error && <p role="status">Loading cook and grocery details…</p>}
    {data && <><section className="panel connected-cook"><span className="cook-avatar" aria-hidden="true">{data.settings.cooks[0]?.name[0] || 'K'}</span><div><h2>{data.settings.cooks.map((c) => c.name).join(', ') || 'No cook connected'}</h2><p><span className="status-dot" />{data.settings.cooks.length ? 'Connected to your household' : 'No active assignment'}</p></div></section>
      <section className="panel"><h2>Grocery approvals</h2><p className="muted">Usual shopper: {data.settings.grocery_purchaser === 'cook' ? 'Cook' : 'Household'}. Purchases are placed externally; nothing here checks out an order.</p>
        {!pending.length && <p className="empty-state">You’re all caught up. No grocery approvals waiting.</p>}
        {pending.map((p) => <article className="approval-card" key={p.id}><div className="section-heading"><h3>Purchase #{p.id}</h3><strong>{rupees(p.amount)}</strong></div><ul>{p.payload.lines.map((line, i) => <li key={i}>{line.ingredient} · {line.quantity} {line.unit} · {rupees(line.actual_cost)}</li>)}</ul><p className="hint">{p.approval_required.join('; ')}</p>{p.blocking_reasons.length > 0 && <p className="error">{p.blocking_reasons.join('; ')}</p>}<button className="primary" disabled={busy || p.blocking_reasons.length > 0} onClick={() => approve(p)}>Approve purchase amount</button></article>)}
      </section>{data.parties.length > 0 && <details className="panel"><summary>Party grocery estimates & approvals</summary>{data.parties.map((meal) => <PartyReview key={`${meal.meal_date}-${meal.slot}-${meal.version}`} household={household} meal={meal} />)}</details>}<section className="panel"><h2>Purchase status</h2>{!data.purchases.length ? <p>No purchase history yet.</p> : data.purchases.map((p) => <div className="purchase-row" key={p.id}><div><strong>Purchase #{p.id}</strong><small>{p.payload.lines.map((l) => l.ingredient).join(', ')}</small></div><span>{p.status.replaceAll('_', ' ')}</span><strong>{p.actual_cost === null ? 'Cost not recorded' : rupees(p.actual_cost)}</strong>{!p.committed_at && data.settings.grocery_purchaser === 'household' && <button className="primary" disabled={busy || p.approval_required.length > 0 || p.blocking_reasons.length > 0} onClick={() => record(p)}>Confirm externally placed purchase</button>}</div>)}</section>
      <details className="panel"><summary>Incoming groceries</summary>{!data.orders.length ? <p>No incoming orders.</p> : data.orders.map((o) => <p key={o.id}><strong>{o.ingredient_key}</strong> · {o.outstanding_quantity} {o.unit} outstanding · {o.status} · {o.expected_arrival ? estimateTime(o.expected_arrival, household.timezone) : 'Arrival time unknown'}</p>)}</details></>}
  </section>;
}
