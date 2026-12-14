import { useEffect, useState } from 'react';
import { api } from '../../lib/api.js';
import { householdDate, displayTime } from '../../lib/dates.js';
import { dayLabel, weekStart } from '../../lib/weeks.js';
import { monthDates, mealEdit } from '../../lib/meals.js';
import { mealPresentation, mealTitle } from '../../lib/mealPresentation.js';
import DietaryChecks from '../../components/DietaryChecks.jsx';
import AssistantPanel from '../assistant/AssistantPanel.jsx';
import MealChoices from './MealChoices.jsx';
import WeeklyMealPlan from './WeeklyMealPlan.jsx';

const slots = ['breakfast', 'lunch', 'dinner'];

function CalendarEvent({ household, meals, onSaved }) {
  const [kind, setKind] = useState('away'), [slot, setSlot] = useState('dinner');
  const [guests, setGuests] = useState('0'), [absent, setAbsent] = useState([]), [tags, setTags] = useState(['vegetarian']);
  const [rule, setRule] = useState(''), [busy, setBusy] = useState(false), [error, setError] = useState('');
  const [savedParty, setSavedParty] = useState(false), [editingMenu, setEditingMenu] = useState(false);
  const meal = meals.find((m) => m.slot === slot);
  async function save(e) {
    e.preventDefault(); setBusy(true); setError('');
    const patch = kind === 'away' ? { absent_diner_ids: [...new Set([...meal.absent_diner_ids, ...absent])],
      skipped: meal.guest_count === 0 && meal.usual_diners.every((p) => meal.absent_diner_ids.includes(p.id) || absent.includes(p.id)) }
      : kind === 'no_cooking' ? { skipped: true }
      : kind === 'dietary' ? { dietary_rule: rule, dietary_tags: tags }
      : { is_party: true, guest_count: Number(guests), skipped: false, dietary_rule: rule, dietary_tags: tags };
    try {
      await api(`/households/${household.id}/meals/${meal.meal_date}/${slot}`, { method: 'PUT', body: mealEdit(meal, patch) });
      setSavedParty(kind === 'occasion'); onSaved('Event saved. The cook sees the updated meal.');
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  return <div className="calendar-event"><form onSubmit={save}><fieldset disabled={busy || !meal || !!meal?.completed_at}><legend>Add an event to a meal</legend>
    <div className="form-grid"><label>Event<select aria-label="Event" value={kind} onChange={(e) => { setKind(e.target.value); setSavedParty(false); }}><option value="away">Member away</option><option value="occasion">Special occasion</option><option value="dietary">Dietary restriction</option><option value="no_cooking">No cooking</option></select></label><label>Meal<select aria-label="Meal" value={slot} onChange={(e) => { setSlot(e.target.value); setAbsent([]); setSavedParty(false); }}>{slots.map((s) => <option key={s} value={s}>{mealTitle(s)}</option>)}</select></label></div>
    {kind === 'away' && <fieldset><legend>Who will be away?</legend>{meal?.usual_diners.map((person) => <label className="checkbox" key={person.id}><input type="checkbox" checked={absent.includes(person.id)} onChange={(e) => setAbsent(e.target.checked ? [...absent, person.id] : absent.filter((id) => id !== person.id))} />{person.name}</label>)}</fieldset>}
    {kind === 'occasion' && <label>Guests in addition to household members<input required type="number" min="0" step="1" value={guests} onChange={(e) => setGuests(e.target.value)} /></label>}
    {['occasion', 'dietary'].includes(kind) && <><DietaryChecks value={tags} onChange={setTags} /><label>Dietary instruction<input value={rule} maxLength={500} onChange={(e) => setRule(e.target.value)} placeholder="For example, vegetarian only" /></label></>}
    {kind === 'no_cooking' && <p className="hint">Only this meal is skipped. Other meals keep their plans.</p>}
    <button className="primary" disabled={kind === 'away' && !absent.length}>{busy ? 'Saving…' : 'Save event'}</button>
  </fieldset>{error && <p className="error" role="alert">{error} <button type="button" onClick={() => onSaved('Reloaded saved meal. Review this event and try again.')}>Reload meal</button></p>}</form>
    {savedParty && meal && <div className="occasion-menu"><h3>Plan the occasion menu</h3><p>{meal.portions} people · {displayTime(meal.serving_time)}. Review AI dishes before confirming, or choose and replace dishes yourself.</p>
      <button onClick={() => setEditingMenu(!editingMenu)}>Choose or replace dishes</button>{editingMenu && <MealChoices key={meal.version} household={household} meal={meal} onSaved={onSaved} onCancel={() => setEditingMenu(false)} />}
      <AssistantPanel compact allowMenuEdits initialMessage={`Suggest a menu using the confirmed diners and dietary rules. Meal date: ${meal.meal_date}, ${slot}.`} key={`${meal.meal_date}-${slot}`} household={household} context={{ surface: 'meal', meal_date: meal.meal_date, slot }} onApplied={() => onSaved('Occasion menu confirmed.')} />
    </div>}
  </div>;
}

export default function HouseholdCalendar({ household, initialDate, onDateChange, openMeal }) {
  const first = initialDate || household.demo?.friday || householdDate(household.timezone);
  const [selected, setSelected] = useState(first), [month, setMonth] = useState(first.slice(0, 7));
  const [meals, setMeals] = useState(null), [error, setError] = useState(''), [retry, setRetry] = useState(0);
  const [notice, setNotice] = useState(''), [eventOpen, setEventOpen] = useState(false), [weekly, setWeekly] = useState(false);
  const calendar = monthDates(month);
  useEffect(() => {
    const controller = new AbortController(); let active = true; setError('');
    async function load() {
      try { const value = await api(`/households/${household.id}/meals?start=${calendar.start}&end=${calendar.end}`, { signal: controller.signal }); if (active) { setMeals(value); setError(''); } }
      catch (e) { if (active && e.name !== 'AbortError') setError(e.message); }
    }
    load(); const changed = (e) => { if (e.detail.householdId === household.id) load(); };
    window.addEventListener('kitchen-data-saved', changed); window.addEventListener('focus', load);
    return () => { active = false; controller.abort(); window.removeEventListener('kitchen-data-saved', changed); window.removeEventListener('focus', load); };
  }, [household.id, month, retry]);
  function choose(date) { if (date.slice(0, 7) !== month) setMeals(null); setSelected(date); setMonth(date.slice(0, 7)); onDateChange(date); setEventOpen(false); }
  function moveMonth(amount) { const date = new Date(`${calendar.start}T12:00:00`); date.setMonth(date.getMonth() + amount); choose(`${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-01`); }
  function saved(message) { setNotice(message); setRetry((v) => v + 1); }
  if (weekly) return <><button className="calendar-back" onClick={() => setWeekly(false)}>← Monthly calendar</button><WeeklyMealPlan household={household} initialDay={selected} initialWeek={weekStart(selected)} onDayChange={choose} openMeal={(date, slot) => { choose(date); openMeal(date, slot); }} /></>;
  const daily = meals?.filter((m) => m.meal_date === selected) || [];
  return <section className="household-calendar"><header className="home-heading"><div><p className="eyebrow">Room for everyday life</p><h1>Calendar</h1><p className="muted">See what’s planned. Make room for what’s coming.</p></div><button onClick={() => setWeekly(true)}>Weekly meal plan</button></header>
    <div className="calendar-toolbar"><button aria-label="Previous month" onClick={() => moveMonth(-1)}>←</button><label>Month<input type="month" value={month} onChange={(e) => { if (e.target.value) choose(e.target.value + '-01'); }} /></label><button aria-label="Next month" onClick={() => moveMonth(1)}>→</button><button onClick={() => choose(householdDate(household.timezone))}>This month</button>{household.demo && <button onClick={() => choose(household.demo.saturday)}>Demo Saturday</button>}</div>
    {error && <p className="error" role="alert">Could not load the calendar. {error} <button onClick={() => setRetry((v) => v + 1)}>Retry calendar</button></p>}
    {!meals && !error && <p role="status">Loading your calendar…</p>}
    <div className="month-grid" aria-label="Monthly meal calendar">{['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((label) => <span className="weekday-label" key={label}>{label}</span>)}{Array.from({ length: calendar.offset }, (_, i) => <span key={`blank-${i}`} />)}{calendar.dates.map((date) => {
      const planned = meals?.filter((m) => m.meal_date === date && m.menu.length && !m.skipped) || [];
      return <button key={date} aria-label={dayLabel(date, { weekday: 'long', month: 'long', day: 'numeric' })} aria-pressed={selected === date} onClick={() => choose(date)}><strong>{Number(date.slice(-2))}</strong><span className="month-menus">{planned.slice(0, 2).map((m) => <small key={m.slot}>{mealTitle(m.slot)} · {m.menu.map((r) => r.name).join(' + ')}</small>)}{!planned.length && meals && <small>Menu pending</small>}</span><span className="calendar-dots" aria-hidden="true">{planned.length ? '●'.repeat(planned.length) : ''}</span></button>;
    })}</div>
    <div className="section-heading calendar-summary-heading"><div><p className="eyebrow">Daily meal summary</p><h2>{dayLabel(selected, { weekday: 'long', month: 'long', day: 'numeric' })}</h2></div><button disabled={!daily.length} onClick={() => setEventOpen(!eventOpen)} aria-expanded={eventOpen}>Add event</button></div>
    {notice && <p role="status" className="success">{notice}</p>}
    <div className="calendar-summary">{daily.map((meal) => { const view = mealPresentation(meal); return <article className="panel" key={meal.slot}><p className="eyebrow">{mealTitle(meal.slot)} · {displayTime(meal.serving_time)}</p><h3>{view.title}</h3><p>{view.noCooking ? 'No cooking needed' : `${meal.portions} people`}</p>{view.dietary.length > 0 && <p className="daily-diet">{view.dietary.join(' · ')}</p>}<button onClick={() => openMeal(selected, meal.slot)}>View {meal.slot}</button></article>; })}</div>
    {eventOpen && daily.length > 0 && <section className="panel"><CalendarEvent key={selected} household={household} meals={daily} onSaved={saved} /></section>}
  </section>;
}
