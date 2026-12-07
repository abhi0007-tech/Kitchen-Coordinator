
import { estimateTime } from '../../lib/dates.js';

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
