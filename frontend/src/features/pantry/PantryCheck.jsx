import { useState } from 'react';

import { api } from '../../lib/api.js';

export default function PantryCheck({ item, householdId, onSaved }) {
  const [state, setState] = useState(item.pantry?.state === 'confirmed' ? item.pantry.quantity === '0' ? 'empty' : 'confirmed' : 'needs_check');
  const [quantity, setQuantity] = useState(item.pantry?.quantity ?? '');
  const [unit, setUnit] = useState(item.unit);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [stale, setStale] = useState(false);
  async function submit(event) {
    event.preventDefault(); setBusy(true); setError(''); setStale(false);
    try {
      await api(`/households/${householdId}/pantry`, { method: 'PUT', body: {
        ingredient: item.ingredient_key, unit, state: state === 'needs_check' ? 'needs_check' : 'confirmed',
        expected_version: item.pantry_version,
        quantity: state === 'needs_check' ? null : state === 'empty' ? '0' : quantity,
      } });
      onSaved(`${item.ingredient}: shared pantry check saved.`);
    } catch (error) { setError(error.message); setStale(error.status === 409); } finally { setBusy(false); }
  }
  return <form className="pantry-form" onSubmit={submit}><fieldset disabled={busy}>
    <label>Pantry check status<select value={state} onChange={(event) => setState(event.target.value)}><option value="needs_check">Needs checking — quantity unknown</option><option value="confirmed">Usable quantity on hand</option><option value="empty">Checked and empty — zero</option></select></label>
    {state === 'confirmed' && <div className="form-grid"><label>Usable quantity<input type="number" min="0" step="any" required value={quantity} onChange={(event) => setQuantity(event.target.value)} /></label><label>Unit<input required maxLength={32} value={unit} onChange={(event) => setUnit(event.target.value)} /></label></div>}
    <p className="hint">Record the total usable balance, not an addition. Repeating 500 g still means 500 g.</p>
    <button type="submit" disabled={busy}>{busy ? 'Saving…' : 'Save pantry check'}</button>
    {error && <p role="alert" className="error">{error}</p>}
    {stale && <button type="button" onClick={() => onSaved('Reloaded the current pantry balance. Review it before saving.')}>Reload pantry balance</button>}
  </fieldset></form>;
}
