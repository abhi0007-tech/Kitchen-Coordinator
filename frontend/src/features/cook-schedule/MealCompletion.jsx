import { useState } from 'react';

import { newKey } from '../../lib/id.js';
import { api } from '../../lib/api.js';

export default function MealCompletion({ household, meal, onCompleted }) {
  const [draft, setDraft] = useState(null), [key, setKey] = useState(newKey);
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  const path = `/households/${household.id}/meals/${meal.meal_date}/${meal.slot}`;
  async function review() {
    setBusy(true); setError('');
    try { setDraft(await api(path + '/completion')); setKey(newKey()); } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  async function complete(e) {
    e.preventDefault(); setBusy(true); setError('');
    try { await api(path + '/complete', { method: 'POST', body: { client_key: key, version: draft.version, usage: draft.usage } }); onCompleted(); }
    catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  if (meal.completed_at) return <section className="completion-form"><p className="success">Completed · ingredient usage saved</p><button disabled={busy} onClick={review}>View saved actual usage</button>{draft && <ul>{draft.usage.map((item) => <li key={`${item.ingredient}-${item.unit}`}>{item.ingredient}: {item.quantity} {item.unit}</li>)}</ul>}{error && <p className="error" role="alert">{error}</p>}</section>;
  if (household.role !== 'cook' || meal.skipped || !meal.menu.length) return null;
  return <section className="completion-form"><button disabled={busy} onClick={review}>Review usage & complete meal</button>
    {draft && <form onSubmit={complete}><fieldset disabled={busy}><legend>Actual ingredients used</legend><p className="hint">Defaults use the current menu and attendance. Confirmed pantry stock is deducted when you complete. Use zero for an ingredient you did not use.</p>
      {draft.usage.map((item, i) => <label key={`${item.ingredient}-${item.unit}`}>{item.ingredient} ({item.unit})<input required type="number" min="0" step="any" value={item.quantity} onChange={(e) => { setKey(newKey()); setDraft((d) => ({ ...d, usage: d.usage.map((row, j) => j === i ? { ...row, quantity: e.target.value } : row) })); }} /></label>)}
      <button className="primary">Confirm completion & deduct stock</button><button type="button" onClick={() => setDraft(null)}>Cancel</button>
    </fieldset></form>}{error && <p className="error" role="alert">{error}</p>}
  </section>;
}
