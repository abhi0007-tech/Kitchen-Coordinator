import { useState } from 'react';
import { api } from '../../lib/api.js';
import { attendanceEdit } from '../../lib/meals.js';

export default function MealAttendance({ household, meal, onSaved }) {
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  const [absent, setAbsent] = useState(meal.absent_diner_ids);
  async function toggle(id, checked) {
    setBusy(true); setError('');
    const next = attendanceEdit({ ...meal, absent_diner_ids: absent }, id, checked);
    setAbsent(next.absent_diner_ids);
    try {
      await api(`/households/${household.id}/meals/${meal.meal_date}/${meal.slot}`, {
        method: 'PUT', body: next,
      });
      onSaved('Attendance saved. Your cook sees the updated headcount.');
    } catch (e) { setAbsent(meal.absent_diner_ids); setError(e.message); } finally { setBusy(false); }
  }
  return <fieldset className="meal-attendance" disabled={busy || !!meal.completed_at}>
    <legend>Who’s eating?</legend><div>{meal.usual_diners.map((person) => <label key={person.id}>
      <input type="checkbox" checked={!absent.includes(person.id)} onChange={(e) => toggle(person.id, e.target.checked)} />{person.name}
    </label>)}</div>{busy && <small role="status">Saving attendance…</small>}{error && <p role="alert" className="error">{error} <button type="button" onClick={() => onSaved('Reloaded current attendance. Please try again.')}>Reload attendance</button></p>}
  </fieldset>;
}
