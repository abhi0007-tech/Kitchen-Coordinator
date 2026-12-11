import { useEffect, useState } from 'react';
import { api } from '../../lib/api.js';

export default function MealChoices({ household, meal, onSaved, onCancel }) {
  const [recipes, setRecipes] = useState(null), [selected, setSelected] = useState(meal.menu.map((r) => r.id));
  const [query, setQuery] = useState(''), [error, setError] = useState(''), [busy, setBusy] = useState(false), [reload, setReload] = useState(0);
  useEffect(() => {
    const controller = new AbortController(); setError('');
    api(`/households/${household.id}/recipes`, { signal: controller.signal }).then(setRecipes)
      .catch((e) => { if (e.name !== 'AbortError') setError(e.message); });
    return () => controller.abort();
  }, [household.id, reload]);
  async function confirm(e) {
    e.preventDefault(); setBusy(true); setError('');
    try {
      await api(`/households/${household.id}/meals/${meal.meal_date}/${meal.slot}/selection`, {
        method: 'POST', body: { recipe_ids: selected, expected_version: meal.version },
      });
      onSaved(`${meal.slot.charAt(0).toUpperCase() + meal.slot.slice(1)} confirmed. Your cook can see the meal.`);
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  const options = recipes?.filter((r) => r.meal_slots.includes(meal.slot) && r.name.toLowerCase().includes(query.toLowerCase()));
  return <form className="meal-choices" onSubmit={confirm} aria-label={`Choose ${meal.slot}`}><fieldset disabled={busy}>
    <legend>What would you like for {meal.slot}?</legend>
    <label>Find a dish<input type="search" value={query} placeholder="Search dishes" onChange={(e) => setQuery(e.target.value)} /></label>
    {!recipes && !error && <p role="status">Loading dish choices…</p>}
    <div className="simple-dish-options">{options?.map((r) => <label className={`simple-dish${selected.includes(r.id) ? ' is-selected' : ''}`} key={r.id}>
      <input type="checkbox" checked={selected.includes(r.id)} disabled={!selected.includes(r.id) && selected.length >= 3} onChange={(e) => setSelected(e.target.checked ? [...selected, r.id] : selected.filter((id) => id !== r.id))} />
      <span><strong>{r.name}</strong><span className="hint">{r.dietary_tags.includes('vegetarian') ? 'Vegetarian' : 'Non-vegetarian'}</span></span>
    </label>)}</div>
    {options?.length === 0 && <p>No dishes match. Try another search.</p>}
    <p className="hint">Choose up to three dishes. Each dish serves everyone eating this meal.</p>
    <div className="button-row"><button className="primary" disabled={!selected.length || !recipes}>{busy ? 'Confirming…' : `Confirm ${meal.slot}`}</button><button type="button" onClick={onCancel}>Cancel</button></div>
  </fieldset>{error && <div role="alert" className="error"><p>{error}</p>{!recipes && <button type="button" onClick={() => setReload((n) => n + 1)}>Retry dish choices</button>}<button type="button" onClick={() => onSaved('Reloaded the meal. Review the current plan before confirming.')}>Reload meal</button></div>}</form>;
}
