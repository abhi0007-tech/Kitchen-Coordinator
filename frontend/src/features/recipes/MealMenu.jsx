import { useEffect, useState } from 'react';

import { SavedMenu } from './SavedMenu.jsx';
import { api } from '../../lib/api.js';
import DishRequest from '../meal-planning/DishRequest.jsx';

export default function MealMenu({ meal, householdId, canPlan, onSaved, onReload }) {
  const [recipes, setRecipes] = useState(null);
  const [selected, setSelected] = useState(() => meal.menu.map((recipe) => recipe.id));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [refresh, setRefresh] = useState(0);
  const [stale, setStale] = useState(false);
  const [editing, setEditing] = useState(!meal.menu.length);
  useEffect(() => { setSelected(meal.menu.map((recipe) => recipe.id)); }, [meal.menu]);
  useEffect(() => {
    if (!canPlan) return;
    const controller = new AbortController();
    api(`/households/${householdId}/recipes`, { signal: controller.signal }).then(setRecipes)
      .catch((error) => { if (error.name !== 'AbortError') setError(error.message); });
    return () => controller.abort();
  }, [householdId, canPlan, refresh]);
  function move(index, offset) {
    setSelected((current) => { const next = [...current]; [next[index], next[index + offset]] = [next[index + offset], next[index]]; return next; });
    setNotice('');
  }
  async function save(event) {
    event.preventDefault(); setBusy(true); setError(''); setNotice(''); setStale(false);
    try {
      const result = await api(`/households/${householdId}/meals/${meal.meal_date}/${meal.slot}/menu`, { method: 'PUT', body: { recipe_ids: selected, expected_version: meal.version } });
      onSaved(result); setNotice(selected.length ? 'Menu saved. Ingredients and estimated times updated.' : 'Menu cleared.');
    } catch (error) { setError(error.message); setStale(error.status === 409 && !!error.detail?.current); } finally { setBusy(false); }
  }
  return <section className="meal-menu" aria-label="Meal menu">
    <div className="section-heading"><div><p className="eyebrow">{canPlan ? 'Next · Choose what to cook' : 'Planned by your cook'}</p><h3>Menu & ingredients</h3></div>{canPlan && meal.menu.length > 0 && <button type="button" aria-expanded={editing} onClick={() => setEditing(!editing)}>{editing ? 'Close dish selection' : 'Change dishes'}</button>}</div>
    {canPlan && <DishRequest householdId={householdId} meal={meal} cook onUse={(ids) => { setSelected(ids); setEditing(true); setNotice('Requested dishes selected. Review and save the menu.'); }} />}
    <SavedMenu meal={meal} />
    {canPlan && editing && <form onSubmit={save}>
      <fieldset disabled={busy || meal.skipped || !!meal.completed_at}>
        <legend>Choose dishes in cooking order</legend>
        <p className="hint">Changes below take effect when you save. Every dish serves all {meal.portions} diners.</p>
        {!recipes ? <p role="status">{error ? 'Recipe collection unavailable.' : 'Loading recipes…'}</p> : <>
          {selected.length > 0 && <ol className="selected-dishes">{selected.map((id, index) => <li key={id}>
            <div><span>{recipes.find((recipe) => recipe.id === id)?.name || 'Recipe unavailable'}</span>{error && recipes.find((recipe) => recipe.id === id)?.name && error.includes(recipes.find((recipe) => recipe.id === id).name) && <p className="selection-conflict" role="alert">{error}</p>}</div>
            <div className="button-row"><button type="button" disabled={index === 0} aria-label={`Cook ${recipes.find((recipe) => recipe.id === id)?.name} earlier`} onClick={() => move(index, -1)}>Earlier</button><button type="button" disabled={index === selected.length - 1} aria-label={`Cook ${recipes.find((recipe) => recipe.id === id)?.name} later`} onClick={() => move(index, 1)}>Later</button><button type="button" onClick={() => setSelected((current) => current.filter((value) => value !== id))}>Remove</button></div>
          </li>)}</ol>}
          <div className="recipe-collection">{recipes.map((recipe) => <div className="recipe-choice" key={recipe.id}>
            <div><strong>{recipe.name}</strong><p className="hint">{recipe.dietary_tags.includes('vegetarian') ? 'Vegetarian' : 'Non-vegetarian'} · {recipe.total_minutes} min · Base {recipe.base_servings} servings</p><details><summary>Base ingredients & tags</summary><p className="hint">{recipe.dietary_tags.join(', ').replaceAll('_', ' ')}</p><ul>{recipe.ingredients.map((item, index) => <li key={index}>{item.quantity} {item.unit} {item.name}</li>)}</ul></details></div>
            <button type="button" disabled={selected.includes(recipe.id)} onClick={() => { setSelected((current) => [...current, recipe.id]); setNotice(''); }}>{selected.includes(recipe.id) ? 'Added' : 'Add dish'}</button>
          </div>)}</div>
        </>}
        <div className="save-row"><button className="primary" disabled={busy || !recipes}>{busy ? 'Saving…' : selected.length ? 'Save menu' : 'Clear menu'}</button><button type="button" onClick={() => { setSelected(meal.menu.map((recipe) => recipe.id)); setError(''); }}>Reset selection</button></div>
      </fieldset>
      {meal.skipped && <p className="hint">The household must reopen this meal before planning it.</p>}
      {error && <p role="alert" className="error">{error} {!recipes && <button type="button" onClick={() => { setError(''); setRefresh((value) => value + 1); }}>Retry recipes</button>}</p>}
      {notice && <p role="status" className="success">{notice}</p>}
      {stale && <button type="button" onClick={onReload}>Reload saved meal</button>}
    </form>}
  </section>;
}
