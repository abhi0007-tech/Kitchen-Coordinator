import { useEffect, useState } from 'react';
import { api } from './api.js';

export const rupees = (value) => `₹${value ?? '0.00'}`;
export function newKey() {
  return globalThis.crypto?.randomUUID?.() || 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (char) => {
    const value = Math.floor(Math.random() * 16); return (char === 'x' ? value : (value & 3) | 8).toString(16);
  });
}

export default function PartyReview({ household, meal }) {
  const [data, setData] = useState(null), [error, setError] = useState(''), [notice, setNotice] = useState('');
  const [budget, setBudget] = useState('3000'), [estimates, setEstimates] = useState([]);
  const [amount, setAmount] = useState(''), [note, setNote] = useState(''), [busy, setBusy] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const path = `/households/${household.id}/meals/${meal.meal_date}/${meal.slot}/party`;
  const cook = household.role === 'cook';
  useEffect(() => {
    let active = true;
    api(path).then((value) => {
      if (!active) return;
      setData(value); setBudget(value.snapshot.budget === '0.00' ? '3000' : value.snapshot.budget);
      setAmount(value.review?.approved_amount ?? value.estimated_cost);
      const saved = value.snapshot.shopping_estimates;
      const lines = value.additional_groceries.filter((item) => Number(item.remaining_to_buy) > 0).map((item) => {
        const previous = saved.find((line) => line.ingredient === item.ingredient_key && line.unit === item.unit);
        return { ingredient: item.ingredient_key, quantity: item.remaining_to_buy, unit: item.unit, estimated_cost: previous?.estimated_cost ?? '' };
      });
      for (const line of saved) if (!lines.some((item) => item.ingredient === line.ingredient && item.unit === line.unit)) lines.push({ ...line, estimated_cost: line.estimated_cost ?? '' });
      setEstimates(lines);
    }).catch((e) => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [path, refresh, meal.portions, meal.menu, meal.serving_time, meal.dietary_rule]);
  async function act(suffix, body, method = 'POST') {
    setBusy(true); setError(''); setNotice('');
    try { await api(path + suffix, { method, body }); setNotice('Party review saved.'); setRefresh((v) => v + 1); }
    catch (e) { setError(e.message); if (e.detail?.current) { setData(e.detail.current); setRefresh((v) => v + 1); } }
    finally { setBusy(false); }
  }
  return <section className="party-review panel"><h3>Party review</h3>
    <p>{meal.meal_date} · {meal.slot} · {meal.serving_time?.slice(0, 5)} · {meal.portions} diners</p>
    {error && <p className="error" role="alert">{error}</p>}{notice && <p className="success" role="status">{notice}</p>}
    {data ? <><p><strong>{data.status.replaceAll('_', ' ')}</strong> · Estimated additional cost {rupees(data.estimated_cost)} · Budget {rupees(data.snapshot.budget)}</p>
      <p className="hint">Committed purchases {rupees(data.committed_cost)} · Remaining budget {rupees(data.remaining_budget)} · Approved {data.review?.approved_amount ? rupees(data.review.approved_amount) : 'Awaiting review'}</p>
      <p>Menu: {data.snapshot.menu.map((dish) => dish.name).join(', ') || 'Choose dishes'}</p>
      <p>Dietary requirements: {[data.snapshot.dietary_rule, ...data.snapshot.dietary_tags, ...data.snapshot.applicable_rules.filter((r) => r.category === 'dietary').map((r) => r.description)].filter(Boolean).join('; ') || 'None'}</p>
      {data.changes.length > 0 && <p className="review-message">Changed since the last submitted version: {data.changes.join(', ')}. Fresh owner review required.</p>}
      {data.missing_prices.length > 0 && <p className="review-message">Missing prices: {data.missing_prices.join(', ')}. The estimate is incomplete.</p>}
      {data.review?.note && <p className="review-message">Owner note: {data.review.note}</p>}
      <details open><summary>Additional groceries & manual price estimates</summary><ul>{data.snapshot.shopping_estimates.map((line, i) => <li key={i}>{line.ingredient}: {line.quantity} {line.unit} · {line.estimated_cost === null ? 'Price missing' : rupees(line.estimated_cost)}</li>)}</ul><p className="hint">These are the saved shopping estimate quantities. Live shortages change as supplies arrive; review snapshots and purchases remain in history.</p></details>
      {data.additional_groceries && <details><summary>Current additional groceries to buy</summary><ul>{data.additional_groceries.filter((item) => Number(item.remaining_to_buy) > 0).map((item) => <li key={`${item.ingredient_key}-${item.unit}`}>{item.ingredient}: {item.remaining_to_buy} {item.unit}{item.provisional ? ' · Provisional; needs checking' : ''}</li>)}</ul></details>}
      {cook && !meal.completed_at && <fieldset disabled={busy}><label>Party budget (INR)<input type="number" min="0" step="0.01" value={budget} onChange={(e) => setBudget(e.target.value)} /></label>
        {estimates.map((line, i) => <label key={`${line.ingredient}-${line.unit}`}>{line.ingredient} · {line.quantity} {line.unit} · estimated line cost (INR)<input type="number" min="0" step="0.01" placeholder="Price missing" value={line.estimated_cost} onChange={(e) => setEstimates((rows) => rows.map((row, j) => j === i ? { ...row, estimated_cost: e.target.value } : row))} /></label>)}
        <div className="button-row"><button onClick={() => act('', { budget, estimates: estimates.map((line) => ({ ...line, estimated_cost: line.estimated_cost === '' ? null : line.estimated_cost })) }, 'PUT')}>Save budget & estimates</button><button className="primary" onClick={() => act('/submit', {})}>Submit saved plan for review</button></div></fieldset>}
      {!cook && !meal.completed_at && data.status === 'submitted' && <fieldset disabled={busy}><label>Approved party amount (INR)<input type="number" min="0" step="0.01" value={amount} onChange={(e) => setAmount(e.target.value)} /></label><label>Review note<input maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} /></label><div className="button-row"><button className="primary" onClick={() => act('/review', { version: data.version, decision: 'approved', approved_amount: amount, note })}>Approve displayed version</button><button onClick={() => act('/review', { version: data.version, decision: 'changes_requested', note })}>Request changes</button></div></fieldset>}
      <button disabled={busy} onClick={() => setRefresh((v) => v + 1)}>Refresh review</button>
      {data.history.length > 0 && <details><summary>Reviewed versions ({data.history.length})</summary><ul>{data.history.map((review) => <li key={review.id}>{review.snapshot.portions} diners · {review.status.replaceAll('_', ' ')} · Estimate {rupees(review.snapshot.shopping_estimates.reduce((sum, line) => sum + Number(line.estimated_cost || 0), 0).toFixed(2))} · Approved {review.approved_amount ? rupees(review.approved_amount) : '—'} {review.note}</li>)}</ul></details>}
    </> : <p>Loading party review…</p>}
  </section>;
}
