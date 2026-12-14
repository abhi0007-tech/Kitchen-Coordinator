import { useState } from 'react';
import { api } from '../../lib/api.js';
import { newKey } from '../../lib/id.js';

export default function MarkPrepared({ household, meal, onSaved, label = 'Mark as prepared' }) {
  const [key] = useState(newKey), [busy, setBusy] = useState(false), [error, setError] = useState('');
  async function prepare() {
    setBusy(true); setError('');
    try {
      await api(`/households/${household.id}/meals/${meal.meal_date}/${meal.slot}/prepared`, {
        method: 'POST', body: { client_key: key, expected_version: meal.version },
      });
      onSaved(`${meal.slot.charAt(0).toUpperCase() + meal.slot.slice(1)} marked as prepared.`);
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  return <div className="prepared-action"><button className="primary" disabled={busy || meal.needs_review} onClick={prepare}>{busy ? 'Saving…' : label}</button><p className="hint">Records the saved recipe quantities as estimated usage.</p>{error && <p role="alert" className="error">{error} <button onClick={() => onSaved('Reloaded the cooking plan. Please review it before continuing.')}>Reload meal</button></p>}</div>;
}
