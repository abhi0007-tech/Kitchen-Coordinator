import { useEffect, useState } from 'react';
import { api } from '../../lib/api.js';
import { householdDate, nextDate } from '../../lib/dates.js';

export default function GroceryRequirements({ household, initialWindow, onWindowChange }) {
  const [window, setWindow] = useState(initialWindow || { start: householdDate(household.timezone), end: nextDate(householdDate(household.timezone)) });
  const [data, setData] = useState(null), [error, setError] = useState(''), [refresh, setRefresh] = useState(0);
  useEffect(() => {
    const controller = new AbortController(); let active = true; setData(null); setError('');
    async function load() {
      try { const result = await api(`/households/${household.id}/groceries?start=${window.start}&end=${window.end}`, { signal: controller.signal }); if (active) { setData(result); setError(''); } }
      catch (e) { if (active && e.name !== 'AbortError') setError(e.message); }
    }
    load(); const timer = setInterval(() => { if (!document.hidden) load(); }, 20000); globalThis.addEventListener('focus', load);
    return () => { active = false; controller.abort(); clearInterval(timer); globalThis.removeEventListener('focus', load); };
  }, [household.id, window.start, window.end, refresh]);
  function change(key, value) { if (value) { const next = { ...window, [key]: value }; setWindow(next); onWindowChange(next); } }
  const needsAttention = (item) => Number(item.remaining_to_buy) > 0 || item.unit_review || item.missing_time;
  const toBuy = data?.items.filter(needsAttention) || [];
  const covered = data?.items.filter((item) => !needsAttention(item)) || [];
  return <section className="simple-groceries" aria-labelledby="groceries-title"><header className="home-heading"><div><p className="eyebrow">For the cook</p><h1 id="groceries-title">Grocery requirements</h1><p>Calculated from confirmed meals. Saved supplies and on-time deliveries are counted once.</p></div><button onClick={() => setRefresh((n) => n + 1)}>Refresh groceries</button></header>
    <div className="form-grid"><label>From<input type="date" value={window.start} onChange={(e) => change('start', e.target.value)} /></label><label>Through<input type="date" value={window.end} onChange={(e) => change('end', e.target.value)} /></label></div>
    {error ? <div className="error" role="alert"><p>{error}</p><button onClick={() => setRefresh((n) => n + 1)}>Retry groceries</button></div> : !data ? <p role="status">Calculating grocery requirements…</p> : <>
      {!data.items.length && <div className="panel"><h2>No groceries needed for these meals</h2><p>Confirmed, unfinished meals will appear here. Prepared or skipped meals add no demand.</p></div>}
      {data.items.length > 0 && <p className="grocery-summary">{toBuy.length ? `${toBuy.length} ingredients to buy or review` : 'Everything is covered by recorded supplies.'}</p>}
      <div className="simple-grocery-list">{toBuy.map((item) => <GroceryItem key={`${item.ingredient_key}-${item.unit}`} item={item} />)}</div>
      {covered.length > 0 && <details className="covered-groceries"><summary>Already covered ({covered.length})</summary><div className="simple-grocery-list">{covered.map((item) => <GroceryItem key={`${item.ingredient_key}-${item.unit}`} item={item} />)}</div></details>}
      {data.notices.length > 0 && <p className="hint">{data.notices.length} meals still need dishes. They are not included in these quantities.</p>}
    </>}
  </section>;
}

function GroceryItem({ item }) {
  return <article className="panel ingredient-card"><div className="section-heading"><h2>{item.ingredient}</h2><strong className="grocery-buy">{item.remaining_to_buy} {item.unit} to buy</strong></div>
        <p className="hint">{item.total_needed} {item.unit} needed · {item.stock_covered} {item.unit} saved stock · {item.orders_covered} {item.unit} on-time deliveries</p>
        {item.provisional && <p className="grocery-note">Estimate: the exact available quantity is unknown.</p>}{item.unit_review && <p className="error">Units need review; incompatible quantities have been kept separate.</p>}{item.missing_time && <p className="grocery-note">Cooking time is needed to confirm delivery coverage.</p>}
        <details><summary>Meals needing this ingredient</summary><ul>{item.allocations.map((row, i) => <li key={i}>{row.meal_date} · {row.slot} · {row.recipe_name}: {row.needed} {item.unit}</li>)}</ul></details>
        {item.grocery_choices.length > 0 && <details><summary>Household grocery preferences</summary><ul className="hint">{item.grocery_choices.map((rule) => <li key={rule.id}>{rule.strictness === 'required' ? 'Required' : 'Preferred'}: {rule.description}</li>)}</ul></details>}
    </article>;
}
