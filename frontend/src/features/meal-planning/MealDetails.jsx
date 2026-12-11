import { useState } from 'react';
import { api } from '../../lib/api.js';
import DietaryChecks from '../../components/DietaryChecks.jsx';

export default function MealDetails({ household, meal, onSaved }) {
  const [draft, setDraft] = useState({ guest_count: meal.guest_count, absent_diner_ids: meal.absent_diner_ids,
    skipped: meal.skipped, is_party: meal.is_party, serving_time: meal.serving_time,
    dietary_rule: meal.dietary_rule, dietary_tags: meal.dietary_tags, expected_version: meal.version });
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  async function save(e) {
    e.preventDefault(); setBusy(true); setError('');
    try { await api(`/households/${household.id}/meals/${meal.meal_date}/${meal.slot}`, { method: 'PUT', body: draft }); onSaved('Meal details saved. Your cook sees the updated plan.'); }
    catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  return <form className="simple-meal-details" onSubmit={save}><fieldset disabled={busy || !!meal.completed_at}><legend>People & dietary needs</legend>
    <label>Guests in addition to household members<input type="number" required min="0" step="1" value={draft.guest_count} onChange={(e) => setDraft({ ...draft, guest_count: e.target.value === '' ? '' : Number(e.target.value) })} /></label>
    <fieldset><legend>Who is eating out?</legend>{meal.usual_diners.map((person) => <label className="checkbox" key={person.id}><input type="checkbox" checked={draft.absent_diner_ids.includes(person.id)} onChange={(e) => setDraft({ ...draft, absent_diner_ids: e.target.checked ? [...draft.absent_diner_ids, person.id] : draft.absent_diner_ids.filter((id) => id !== person.id) })} />{person.name}</label>)}</fieldset>
    <label className="checkbox"><input type="checkbox" checked={draft.skipped} onChange={(e) => setDraft({ ...draft, skipped: e.target.checked })} />No cooking needed for this meal</label>
    <label className="checkbox"><input type="checkbox" checked={draft.is_party} onChange={(e) => setDraft({ ...draft, is_party: e.target.checked })} />Make this meal a party</label>
    <DietaryChecks value={draft.dietary_tags} onChange={(dietary_tags) => setDraft({ ...draft, dietary_tags })} />
    <label>Meal-specific dietary rule<input maxLength={500} value={draft.dietary_rule} onChange={(e) => setDraft({ ...draft, dietary_rule: e.target.value })} placeholder="For example, vegetarian only" /></label>
    <button>Save meal details</button>
  </fieldset>{error && <p className="error" role="alert">{error} <button type="button" onClick={() => onSaved('Reloaded the meal. Please review the current details.')}>Reload meal</button></p>}</form>;
}
