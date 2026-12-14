import { useState } from 'react';
import { api } from '../../lib/api.js';

export default function MealIdeas({ household, meal, onSaved }) {
  const [result, setResult] = useState(null), [busy, setBusy] = useState(false), [error, setError] = useState('');
  const path = `/households/${household.id}/meals/${meal.meal_date}/${meal.slot}`;
  async function suggest() {
    setBusy(true); setError('');
    try { setResult(await api(path + '/ideas', { method: 'POST', body: {} })); }
    catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  async function choose(recipe) {
    setBusy(true); setError('');
    try {
      await api(path + '/selection', { method: 'POST', body: { recipe_ids: [recipe.id], expected_version: meal.version } });
      onSaved(`${recipe.name} confirmed. Your cook has the updated plan.`);
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  return <div className="meal-ideas">
    {!result ? <button disabled={busy} onClick={suggest}>{busy ? 'Finding dishes…' : 'Suggest 3 dishes'}</button> : <>
      <p className="hint">{result.mode === 'demo' ? 'Offline demo ideas' : 'AI ideas for your household'} · select one to confirm</p>
      <div className="idea-list">{result.choices.map(({ recipe, reason }) => <button disabled={busy} key={recipe.id} onClick={() => choose(recipe)}>
        <strong>{recipe.name}</strong><span>{reason}</span><small>Select dish →</small>
      </button>)}</div></>}
    {result && <button disabled={busy} onClick={suggest}>{busy ? 'Finding dishes…' : 'Refresh suggestions'}</button>}
    {error && <div role="alert" className="error"><p>{error}</p><button disabled={busy} onClick={suggest}>Retry ideas</button><p className="hint">You can still choose dishes manually.</p></div>}
  </div>;
}
