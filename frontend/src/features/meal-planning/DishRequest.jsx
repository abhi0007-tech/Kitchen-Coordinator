import { useEffect, useState } from 'react';
import { api } from '../../lib/api.js';

export default function DishRequest({ householdId, meal, cook = false, onSaved, onUse }) {
  const requested = meal.requested_dishes || [];
  const [recipes, setRecipes] = useState(null);
  const [selected, setSelected] = useState(requested.map((r) => r.id));
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [stale, setStale] = useState(null);
  const [busy, setBusy] = useState(false);
  const [refresh, setRefresh] = useState(0);
  useEffect(() => { setSelected((meal.requested_dishes || []).map((r) => r.id)); }, [meal.version]);
  useEffect(() => {
    if (cook) return;
    const controller = new AbortController();
    api(`/households/${householdId}/recipes`, { signal: controller.signal }).then(setRecipes)
      .catch((e) => { if (e.name !== 'AbortError') setError(e.message); });
    return () => controller.abort();
  }, [householdId, cook, refresh]);
  async function save(e) {
    e.preventDefault(); setBusy(true); setError(''); setNotice(''); setStale(null);
    try {
      const result = await api(`/households/${householdId}/meals/${meal.meal_date}/${meal.slot}/dish-request`, {
        method: 'PUT', body: { recipe_ids: selected, expected_version: meal.version },
      });
      onSaved(result); setNotice(selected.length ? 'Dish request sent. Your cook will review it and save the final menu.' : 'Dish request cleared. The confirmed menu is unchanged.');
    } catch (e) { setError(e.message); if (e.status === 409 && e.detail?.current) setStale(e.detail.current); }
    finally { setBusy(false); }
  }
  if (cook) return requested.length > 0 && <aside className="household-dish-request"><h4>Requested by the household</h4><p>{requested.map((r) => r.name).join(' and ')}</p><p className="hint">A request, not a confirmed menu. Check the meal rules before saving.</p>{onUse && !meal.skipped && !meal.completed_at && <button type="button" onClick={() => onUse(requested.map((r) => r.id))}>Use requested dishes</button>}</aside>;
  return <section className="panel dish-request" aria-label="Household dish choices"><h3>What would you like for {meal.slot}?</h3><p>Choose up to three dishes, then send your request. Your cook reviews it and saves the final menu.</p>
    <form onSubmit={save}><fieldset disabled={busy || meal.skipped || !meal.portions || !!meal.completed_at}>
      <legend>Request dishes</legend>
      {!recipes ? <p role="status">{error ? 'Dish options unavailable.' : 'Loading dish options…'}</p> : <div className="dish-options">{recipes.filter((r) => r.meal_slots.includes(meal.slot) || selected.includes(r.id)).map((r) => <label className="checkbox" key={r.id}><input type="checkbox" checked={selected.includes(r.id)} disabled={!selected.includes(r.id) && selected.length >= 3} onChange={(e) => { setSelected(e.target.checked ? [...selected, r.id] : selected.filter((id) => id !== r.id)); setNotice(''); }} /><span>{r.name}<span className="hint">{r.dietary_tags.includes('vegetarian') ? 'Vegetarian' : 'Non-vegetarian'}</span></span></label>)}</div>}
      <button className="primary" disabled={!recipes}>{busy ? 'Sending…' : selected.length ? 'Send dish request to cook' : 'Clear dish request'}</button>
    </fieldset></form>
    {meal.skipped && <p className="hint">Reopen the meal before requesting dishes.</p>}
    {error && <p role="alert" className="error">{error} <button type="button" onClick={() => { setError(''); setRecipes(null); setRefresh((n) => n + 1); }}>Reload dish options</button></p>}
    {notice && <p role="status" className="success">{notice}</p>}
    {stale && <button type="button" onClick={() => { onSaved(stale); setStale(null); setError(''); }}>Reload saved meal</button>}
  </section>;
}
