import { useEffect, useState } from 'react';
import { api } from './api.js';

export function estimateTime(value, timezone) {
  return new Intl.DateTimeFormat(undefined, { timeZone: timezone, month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }).format(new Date(value));
}

const statusText = {
  completed: 'Completed — no further cooking tasks or grocery demand.',
  skipped: 'Skipped — no cooking tasks.', no_portions: 'No diners — no cooking tasks.',
  choose_dishes: 'Choose dishes', time_needed: 'Serving time needed before a schedule can be calculated.',
};

export function SavedMenu({ meal, compact = false }) {
  return <div className="saved-menu">
    {meal.schedule_status !== 'ready' && <p className="menu-status">{statusText[meal.schedule_status]}</p>}
    {!meal.serving_time && !meal.skipped && meal.portions > 0 && meal.schedule_status !== 'time_needed' && <p className="menu-status">{statusText.time_needed}</p>}
    {meal.needs_review && <div className="review-message" role="status"><strong>Menu needs review</strong><ul>{meal.menu_conflicts.map((item, index) => <li key={index}>{item.message}</li>)}</ul></div>}
    {(meal.menu || []).map((recipe) => {
      const task = meal.cooking_tasks.find((item) => item.recipe_id === recipe.id);
      return <section className="saved-dish" key={recipe.id}>
        <div className="section-heading"><strong>{recipe.name}</strong><span className="badge">{recipe.servings} servings{recipe.needs_review ? ' · Review needed' : ''}</span></div>
        {task && <p className="estimate">Estimated start: <strong>{estimateTime(task.estimated_start, meal.timezone)}</strong><br />{recipe.prep_minutes} min prep + {recipe.cook_minutes} min cooking · Finish {estimateTime(task.estimated_finish, meal.timezone)}</p>}
        {!compact && <p className="hint">Each dish serves the whole meal. Base recipe: {recipe.base_servings} servings.</p>}
        {!meal.skipped && <ul className="ingredients">{recipe.ingredients.map((item, index) => <li key={index}><span>{item.name}</span><strong>{item.quantity} {item.unit}</strong></li>)}</ul>}
      </section>;
    })}
    {meal.cooking_tasks.length > 0 && <p className="hint">Estimates for one cook working sequentially in the saved dish order. Times use {meal.timezone}.</p>}
    {meal.schedule_note && <p className="hint">{meal.schedule_note}</p>}
  </div>;
}

export default function MealMenu({ meal, householdId, canPlan, onSaved }) {
  const [recipes, setRecipes] = useState(null);
  const [selected, setSelected] = useState(() => meal.menu.map((recipe) => recipe.id));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [refresh, setRefresh] = useState(0);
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
    event.preventDefault(); setBusy(true); setError(''); setNotice('');
    try {
      const result = await api(`/households/${householdId}/meals/${meal.meal_date}/${meal.slot}/menu`, { method: 'PUT', body: { recipe_ids: selected } });
      onSaved(result); setNotice(selected.length ? 'Menu saved. Ingredients and estimated times updated.' : 'Menu cleared.');
    } catch (error) { setError(error.message); } finally { setBusy(false); }
  }
  return <section className="meal-menu" aria-label="Meal menu">
    <p className="eyebrow">{canPlan ? 'Cook’s meal plan' : 'Planned by your cook'}</p><h3>Menu & ingredients</h3>
    <SavedMenu meal={meal} />
    {canPlan && <form onSubmit={save}>
      <fieldset disabled={busy || meal.skipped || !!meal.completed_at}>
        <legend>Choose dishes in cooking order</legend>
        <p className="hint">Changes below take effect when you save. Every dish serves all {meal.portions} diners.</p>
        {!recipes ? <p role="status">{error ? 'Recipe collection unavailable.' : 'Loading recipes…'}</p> : <>
          {selected.length > 0 && <ol className="selected-dishes">{selected.map((id, index) => <li key={id}>
            <span>{recipes.find((recipe) => recipe.id === id)?.name || 'Recipe unavailable'}</span>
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
    </form>}
  </section>;
}
