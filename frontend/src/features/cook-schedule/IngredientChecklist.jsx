import { useState } from 'react';
import { api } from '../../lib/api.js';
import { ingredientState } from '../../lib/cookPresentation.js';
import { estimateTime } from '../../lib/dates.js';

function IngredientRow({ household, meal, item, onSaved }) {
  const [quantity, setQuantity] = useState(''), [measuring, setMeasuring] = useState(false);
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  const status = ingredientState(item);
  const checkedAt = item.coverage_checks?.find((c) => c.valid)?.checked_at || item.pantry?.checked_at;
  async function check(state) {
    setBusy(true); setError('');
    try {
      await api(`/households/${household.id}/meals/${meal.meal_date}/${meal.slot}/ingredient-check`, { method: 'POST', body: {
        ingredient: item.ingredient_key, unit: item.unit, state, expected_version: meal.version,
        pantry_version: item.pantry_version, ...(state === 'partial' ? { quantity } : {}),
      } });
      onSaved();
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  return <article className="cook-ingredient"><div className="section-heading"><h4>{item.ingredient}</h4><span className={`badge ingredient-${status.toLowerCase().replaceAll(' ', '-')}`}>{status}</span></div>
    <p><strong>{item.total_needed} {item.unit} needed</strong> · {item.remaining_to_buy} {item.unit} to buy</p>
    <p className="hint">{item.stock_covered} stock · {item.meal_coverage} meal-only check · {item.orders_covered} expected delivery ({item.unit})</p>
    {item.missing_time && <p className="review-message">Cooking time needed before delivery coverage is confirmed.</p>}
    {item.needs_recheck && <p className="review-message">The meal changed. Check this ingredient again.</p>}
    <p className="hint">{checkedAt ? `Last checked ${estimateTime(checkedAt, household.timezone)}` : 'Not checked yet'}</p>
    <fieldset disabled={busy || !!meal.completed_at}><legend className="sr-only">Check {item.ingredient}</legend><div className="check-buttons">
      <button type="button" disabled={item.unit_review} onClick={() => check('available')}>Available</button><button type="button" onClick={() => setMeasuring(!measuring)}>Partial / quantity</button><button type="button" onClick={() => check('missing')}>Missing</button>
    </div><p className="hint">Available means enough for this meal only. It replaces any old exact balance with unknown; no leftovers are promised. Missing records checked, empty stock.</p>
    {measuring && <form onSubmit={(e) => { e.preventDefault(); check('partial'); }}><label>Total usable quantity on hand ({item.unit})<input required type="number" min="0" step="any" inputMode="decimal" value={quantity} onChange={(e) => setQuantity(e.target.value)} /></label><button className="primary">Save quantity</button><p className="hint">Replaces the measured balance; repeated checks never add stock.</p></form>}
    </fieldset>{error && <p role="alert" className="error">{error} <button onClick={onSaved}>Reload ingredient</button></p>}
  </article>;
}

export default function IngredientChecklist({ household, meal, items, onSaved }) {
  return <section className="cook-checklist" aria-label="Meal ingredient checklist"><h3>Check ingredients</h3>{!items.length ? <p>No ingredient demand for this meal.</p> : items.map((item) => <IngredientRow key={`${item.ingredient_key}-${item.unit}-${item.pantry_version}-${JSON.stringify(item.coverage_checks)}`} household={household} meal={meal} item={item} onSaved={onSaved} />)}</section>;
}
