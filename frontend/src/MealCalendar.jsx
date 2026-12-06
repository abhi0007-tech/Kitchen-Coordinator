import { useEffect, useState } from 'react';
import { api } from './api.js';
import { RuleList } from './FoodPreferences.jsx';
import MealMenu from './MealMenu.jsx';
import DietaryChecks from './DietaryChecks.jsx';
import PartyReview from './PartyReview.jsx';
import MealCompletion from './MealCompletion.jsx';
import AssistantPanel from './AssistantPanel.jsx';

export function localDate(day = new Date()) { return `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, '0')}-${String(day.getDate()).padStart(2, '0')}`; }
function dateObject(value) { return new Date(`${value}T12:00:00`); }
function weekFor(value) {
  const start = dateObject(value); start.setDate(start.getDate() - (start.getDay() + 6) % 7);
  return Array.from({ length: 7 }, (_, index) => { const day = new Date(start); day.setDate(day.getDate() + index); return day; });
}
export function displayTime(value) {
  if (!value) return 'Time not set';
  const [hours, minutes] = value.split(':').map(Number);
  return `${hours % 12 || 12}:${String(minutes).padStart(2, '0')} ${hours >= 12 ? 'PM' : 'AM'}`;
}
const title = (slot) => slot.charAt(0).toUpperCase() + slot.slice(1);

export default function MealCalendar({ household, initialSelection, checkIngredients }) {
  const [day, setDay] = useState(() => initialSelection?.date || new Intl.DateTimeFormat('en-CA', { timeZone: household.timezone || 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date()));
  const [slot, setSlot] = useState(initialSelection?.slot || 'dinner');
  const [meals, setMeals] = useState(null);
  const [error, setError] = useState('');
  const [refresh, setRefresh] = useState(0);
  const [notice, setNotice] = useState('');
  const readOnly = household.role === 'cook';
  useEffect(() => {
    const controller = new AbortController(); setMeals(null); setError('');
    api(`/households/${household.id}/meals?start=${day}&end=${day}`, { signal: controller.signal })
      .then(setMeals).catch((error) => { if (error.name !== 'AbortError') setError(error.message); });
    return () => controller.abort();
  }, [household.id, day, refresh]);
  function chooseDay(nextDay) { if (nextDay) { setDay(nextDay); setNotice(''); } }
  function saved(meal) {
    setMeals((current) => current?.map((item) => item.slot === meal.slot && item.meal_date === meal.meal_date ? meal : item) ?? current);
    setNotice(`${meal.meal_date} ${title(meal.slot)} saved. ${meal.skipped ? 'Skipped · 0 portions.' : `${meal.portions} portions.`}`);
  }
  const selected = meals?.find((meal) => meal.slot === slot);
  return <section aria-labelledby="calendar-title">
    <div className="section-heading"><div><h2 id="calendar-title">Your meal calendar</h2><p className="muted">{readOnly ? 'Saved plans, serving times, and portions for your kitchen.' : 'Plan who’s home, who’s out, and who’s joining.'}</p></div><button type="button" onClick={() => { setRefresh((value) => value + 1); setNotice(''); }}>Refresh plan</button></div>
    <AssistantPanel household={household} context={{ surface: readOnly ? 'meal' : 'calendar', meal_date: day, slot }} onApplied={() => setRefresh((value) => value + 1)} /><div className="calendar-navigation"><label>Choose a date<input type="date" required value={day} onChange={(e) => chooseDay(e.target.value)} /></label><span className="muted">{dateObject(day).toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' })}</span></div>
    <div className="week-strip" aria-label="Days of this week">{weekFor(day).map((date) => <button type="button" key={localDate(date)} aria-pressed={day === localDate(date)} onClick={() => chooseDay(localDate(date))}><span>{date.toLocaleDateString(undefined, { weekday: 'short' })}</span><strong>{date.getDate()}</strong></button>)}</div>
    {notice && <p className="success" role="status">{notice}</p>}{error && <p className="error" role="alert">{error} <button onClick={() => setRefresh((value) => value + 1)}>Retry</button></p>}{!meals && !error && <p role="status">Loading meals…</p>}
    {meals && <><div className="meal-cards" aria-label="Meal slots">{meals.map((meal) => <button key={meal.slot} className={`meal-card ${meal.skipped ? 'is-skipped' : ''}`} aria-pressed={slot === meal.slot} onClick={() => { setSlot(meal.slot); setNotice(''); }}>
      <span className="meal-card-top"><strong>{title(meal.slot)}</strong><span className="badge">{meal.completed_at ? 'Completed' : meal.skipped ? 'Skipped' : meal.is_party ? 'Party' : meal.id ? 'Saved' : 'Usual plan'}</span></span>
      <span className="portion-count">{meal.portions}<span> portions</span></span><span className="muted">{meal.serving_time ? displayTime(meal.serving_time) : 'No serving time set'}</span>{meal.dietary_rule && <span className="meal-rule">{meal.dietary_rule}</span>}
      {meal.menu.length > 0 && <span className="meal-rule">{meal.menu.map((recipe) => recipe.name).join(', ')}</span>}{meal.needs_review && <span className="badge review">Menu needs review</span>}
    </button>)}</div>{selected && <MealDetail key={`${day}-${slot}-${refresh}-${selected.id}`} meal={selected} householdId={household.id} readOnly={readOnly} onSaved={saved} checkIngredients={checkIngredients} />}</>}
  </section>;
}

function MealDetail({ meal, householdId, readOnly, onSaved, checkIngredients }) {
  const [draft, setDraft] = useState({ absent_diner_ids: [...meal.absent_diner_ids], guest_count: String(meal.guest_count), skipped: meal.skipped, is_party: meal.is_party, serving_time: meal.serving_time?.slice(0, 5) || '', dietary_rule: meal.dietary_rule, dietary_tags: meal.dietary_tags || [] });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  function change(key, value) { setDraft((current) => ({ ...current, [key]: value })); }
  function markOut(id, checked) { change('absent_diner_ids', checked ? [...draft.absent_diner_ids, id] : draft.absent_diner_ids.filter((value) => value !== id)); }
  async function submit(event) {
    event.preventDefault(); setBusy(true); setError('');
    try {
      const guestCount = Number(draft.guest_count);
      if (draft.guest_count === '' || !Number.isInteger(guestCount) || guestCount < 0) throw new Error('Enter a non-negative whole number of guests.');
      onSaved(await api(`/households/${householdId}/meals/${meal.meal_date}/${meal.slot}`, { method: 'PUT', body: { ...draft, guest_count: guestCount, serving_time: draft.serving_time || null } }));
    } catch (error) { setError(error.message); } finally { setBusy(false); }
  }
  return <div className="detail-layout">
    <section className="panel" aria-labelledby="meal-detail-title">
      <div className="section-heading"><div><p className="eyebrow">{readOnly ? 'Saved meal details' : 'Plan this meal'}</p><h3 id="meal-detail-title">{title(meal.slot)} · {dateObject(meal.meal_date).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}</h3></div><span className="badge">{meal.portions} portions{!meal.id && ' · usual plan'}</span></div>
      {readOnly ? <div className="read-only-detail">
        <p><strong>{meal.skipped ? 'Skipped — 0 portions' : `${meal.is_party ? 'Party · ' : ''}${title(meal.slot)} for ${meal.portions}`}</strong></p><p>Serving time: {displayTime(meal.serving_time)}</p><p>Meal dietary rule: {meal.dietary_rule || 'None added'}</p><p>Guests in addition to household members: {meal.guest_count}</p>
        <ul className="diner-list">{meal.usual_diners.map((person) => <li key={person.id}><span>{person.name}</span><span className="muted">{meal.skipped ? 'Meal skipped' : meal.absent_diner_ids.includes(person.id) ? 'Eating out' : 'Eating at home'}</span></li>)}</ul><p className="hint">The household manages this plan. Refresh to see their latest changes.</p>
      </div> : <form onSubmit={submit}><fieldset disabled={busy || !!meal.completed_at}>
        <label className="checkbox prominent"><input type="checkbox" checked={draft.skipped} onChange={(e) => change('skipped', e.target.checked)} /><span>Skip this meal<span className="hint">The cook will see 0 portions.</span></span></label>
        <fieldset disabled={draft.skipped}><legend>Who usually eats this meal?</legend><p className="hint">Mark a person as eating out for this meal only.</p>
          <div className="diner-list">{meal.usual_diners.map((person) => <label className="checkbox diner-row" key={person.id}><input type="checkbox" checked={draft.absent_diner_ids.includes(person.id)} onChange={(e) => markOut(person.id, e.target.checked)} /><span>{person.name}</span><span className="muted">Eating out</span></label>)}</div>
          <label>Guests in addition to household members<input type="number" min="0" max="2147483647" step="1" required value={draft.guest_count} onChange={(e) => change('guest_count', e.target.value)} /></label>
          <label className="checkbox"><input type="checkbox" checked={draft.is_party} onChange={(e) => change('is_party', e.target.checked)} /><span>Make this meal a party<span className="hint">Uses this meal’s household diners and guests.</span></span></label>
          <div className="form-grid"><label>Serving time{draft.is_party ? ' (required for a party)' : ' (optional)'}<input type="time" required={draft.is_party} value={draft.serving_time} onChange={(e) => change('serving_time', e.target.value)} /></label><label>Meal-specific dietary rule<input placeholder="e.g. Vegetarian" maxLength={500} value={draft.dietary_rule} onChange={(e) => change('dietary_rule', e.target.value)} /></label></div>
          <DietaryChecks value={draft.dietary_tags} onChange={(tags) => change('dietary_tags', tags)} />
        </fieldset>{error && <p className="error" role="alert">{error}</p>}<div className="save-row"><button className="primary" disabled={busy}>{busy ? 'Saving…' : 'Save meal'}</button><span className="hint">Portions update after saving.</span></div>
      </fieldset></form>}
      <MealMenu meal={meal} householdId={householdId} canPlan={readOnly} onSaved={onSaved} />
      {meal.menu.length > 0 && !meal.skipped && <button onClick={() => checkIngredients(meal.meal_date, meal.slot)}>{readOnly ? 'Check ingredients' : 'View ingredients'}</button>}
      <MealCompletion household={{ id: householdId, role: readOnly ? 'cook' : 'household' }} meal={meal} onCompleted={async () => onSaved(await api(`/households/${householdId}/meals/${meal.meal_date}/${meal.slot}`))} />
      {meal.is_party && <PartyReview household={{ id: householdId, role: readOnly ? 'cook' : 'household' }} meal={meal} />}
    </section><aside className="panel rules-aside"><p className="eyebrow">For this meal</p><h3>Household food rules</h3><RuleList rules={meal.applicable_rules} /><p className="hint">Required dietary rules are checked when the cook saves a menu. Weekly targets are advisory. Grocery choices are retained for purchasing.</p></aside>
  </div>;
}
