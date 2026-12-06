import { useEffect, useState } from 'react';
import { api } from './api.js';
import DietaryChecks from './DietaryChecks.jsx';

const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const SLOTS = ['breakfast', 'lunch', 'dinner'];
const blankRule = () => ({ description: '', category: 'grocery', strictness: 'required', schedule: 'always', weekdays: [], applies_on: '', meal_slots: [...SLOTS], weekly_count: '2', required_tags: [] });

export function ruleTiming(rule) {
  const when = rule.schedule === 'weekdays' ? rule.weekdays.map((day) => DAYS[day]).join(', ') : rule.schedule === 'date' ? rule.applies_on : 'Every day';
  return `${when} · ${rule.meal_slots.join(', ')}${rule.category === 'weekly_target' ? ` · ${rule.weekly_count} per week` : ''}`;
}

export function RuleList({ rules, onEdit, onDelete, busy = false }) {
  return rules.length ? <ul className="rule-list">{rules.map((rule) => <li key={rule.id}>
    <div className="rule-meta"><span className={`badge ${rule.strictness}`}>{rule.strictness === 'target' ? 'Weekly target' : rule.strictness}</span><span className="hint">{rule.category === 'grocery' ? 'Grocery choice' : rule.category === 'dietary' ? 'Dietary rule' : 'Meal target'}</span></div>
    <p className="rule-description">{rule.description}</p><p className="hint">{ruleTiming(rule)}</p>{rule.required_tags?.length > 0 && <p className="hint">Checks: {rule.required_tags.join(', ').replaceAll('_', ' ')}</p>}
    {onEdit && <div className="button-row"><button className="text-button" disabled={busy} onClick={() => onEdit(rule)}>Edit</button><button className="text-button danger" disabled={busy} onClick={() => onDelete(rule)}>Remove</button></div>}
  </li>)}</ul> : <p className="muted">No food rules added for this selection.</p>;
}

export default function FoodPreferences({ household }) {
  const [rules, setRules] = useState(null);
  const [draft, setDraft] = useState(blankRule);
  const [editing, setEditing] = useState(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const readOnly = household.role === 'cook';
  const base = `/households/${household.id}/rules`;
  useEffect(() => {
    const controller = new AbortController(); setError('');
    api(base, { signal: controller.signal }).then(setRules)
      .catch((error) => { if (error.name !== 'AbortError') setError(error.message); });
    return () => controller.abort();
  }, [base, refresh]);
  function change(key, value) { setDraft((current) => ({ ...current, [key]: value })); }
  function toggle(key, value, checked) { change(key, checked ? [...draft[key], value] : draft[key].filter((item) => item !== value)); }
  function reset() { setEditing(null); setDraft(blankRule()); }
  function edit(rule) { setEditing(rule.id); setDraft({ ...rule, applies_on: rule.applies_on || '', weekly_count: String(rule.weekly_count ?? 2) }); setError(''); setNotice(''); }
  async function submit(event) {
    event.preventDefault(); setBusy(true); setError(''); setNotice('');
    try {
      if (!draft.meal_slots.length) throw new Error('Choose at least one meal slot.');
      if (draft.schedule === 'weekdays' && !draft.weekdays.length) throw new Error('Choose at least one weekday.');
      const data = {
        description: draft.description, category: draft.category,
        strictness: draft.category === 'weekly_target' ? 'target' : draft.strictness,
        schedule: draft.category === 'weekly_target' ? 'always' : draft.schedule,
        weekdays: draft.category !== 'weekly_target' && draft.schedule === 'weekdays' ? draft.weekdays : [],
        applies_on: draft.category !== 'weekly_target' && draft.schedule === 'date' ? draft.applies_on : null,
        meal_slots: draft.meal_slots, weekly_count: draft.category === 'weekly_target' ? Number(draft.weekly_count) : null,
        required_tags: draft.category === 'dietary' ? draft.required_tags || [] : [],
      };
      const saved = await api(editing ? `${base}/${editing}` : base, { method: editing ? 'PUT' : 'POST', body: data });
      setRules((current) => editing ? current.map((rule) => rule.id === editing ? saved : rule) : [...(current || []), saved]);
      reset(); setNotice('Food preference saved and shared with your cook.');
    } catch (error) { setError(error.message); } finally { setBusy(false); }
  }
  async function remove(rule) {
    setBusy(true); setError(''); setNotice('');
    try {
      await api(`${base}/${rule.id}`, { method: 'DELETE' });
      setRules((current) => current.filter((item) => item.id !== rule.id));
      if (editing === rule.id) reset();
      setNotice('Food preference removed.');
    } catch (error) { setError(error.message); } finally { setBusy(false); }
  }
  return <section aria-labelledby="preferences-title">
    <div className="section-heading"><div><h2 id="preferences-title">Food preferences</h2><p className="muted">Grocery choices, weekly targets, and the traditions you keep.</p></div><button onClick={() => setRefresh((value) => value + 1)}>Refresh rules</button></div>
    {error && <p className="error" role="alert">{error}</p>}{notice && <p className="success" role="status">{notice}</p>}
    <div className={`preferences-layout ${readOnly ? 'read-only' : ''}`}>
      <section className="panel"><h3>{readOnly ? 'Your household’s rules' : 'Shared with your cook'}</h3>{!rules ? <p role="status">{error ? 'Rules could not be loaded. Use Refresh rules to retry.' : 'Loading food preferences…'}</p> : <RuleList rules={rules} busy={busy} onEdit={readOnly ? undefined : edit} onDelete={remove} />}</section>
      {!readOnly && <section className="panel rule-editor"><h3>{editing ? 'Edit food preference' : 'Add a food preference'}</h3>
        <form onSubmit={submit}><fieldset disabled={busy || !rules}>
          <label>Rule description<textarea required maxLength={500} rows={3} placeholder="e.g. Use organic vegetables" value={draft.description} onChange={(e) => change('description', e.target.value)} /></label>
          <label>Rule type<select value={draft.category} onChange={(e) => setDraft((current) => ({ ...current, category: e.target.value, strictness: e.target.value === 'weekly_target' ? 'target' : 'required', schedule: 'always' }))}><option value="grocery">Grocery choice</option><option value="weekly_target">Weekly meal target</option><option value="dietary">Religious or dietary rule</option></select></label>
          {draft.category === 'weekly_target' ? <label>Target meals per week<input type="number" min="0" max="2147483647" step="1" required value={draft.weekly_count} onChange={(e) => change('weekly_count', e.target.value)} /></label> : <>
            <label>How strictly does it apply?<select value={draft.strictness} onChange={(e) => change('strictness', e.target.value)}><option value="required">Required — always follow</option><option value="preferred">Preferred — when available</option></select></label>
            <label>When does it apply?<select value={draft.schedule} onChange={(e) => change('schedule', e.target.value)}><option value="always">Every day</option><option value="weekdays">Selected weekdays</option><option value="date">A specific date</option></select></label>
            {draft.schedule === 'weekdays' && <fieldset><legend>Days of the week</legend><div className="day-checkboxes">{DAYS.map((day, index) => <label className="checkbox" key={day}><input type="checkbox" checked={draft.weekdays.includes(index)} onChange={(e) => toggle('weekdays', index, e.target.checked)} />{day}</label>)}</div></fieldset>}
            {draft.schedule === 'date' && <label>Date<input type="date" required value={draft.applies_on} onChange={(e) => change('applies_on', e.target.value)} /></label>}
          </>}
          {draft.category === 'dietary' && <DietaryChecks value={draft.required_tags || []} onChange={(tags) => change('required_tags', tags)} />}
          <fieldset><legend>Applies to these meals</legend><div className="button-row">{SLOTS.map((slot) => <label className="checkbox" key={slot}><input type="checkbox" checked={draft.meal_slots.includes(slot)} onChange={(e) => toggle('meal_slots', slot, e.target.checked)} />{slot}</label>)}</div></fieldset>
          <div className="save-row"><button className="primary" disabled={busy}>{busy ? 'Saving…' : editing ? 'Save changes' : 'Add preference'}</button>{editing && <button type="button" onClick={reset}>Cancel edit</button>}</div>
        </fieldset></form>
      </section>}
    </div>
  </section>;
}
