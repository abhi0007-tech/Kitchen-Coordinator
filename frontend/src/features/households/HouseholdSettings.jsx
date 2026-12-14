import { useEffect, useState } from 'react';
import { api } from '../../lib/api.js';
import FoodPreferences from '../meal-planning/FoodPreferences.jsx';

export default function HouseholdSettings({ household }) {
  const [data, setData] = useState(null), [draft, setDraft] = useState(null), [error, setError] = useState('');
  const [busy, setBusy] = useState(false), [notice, setNotice] = useState(''), [retry, setRetry] = useState(0);
  useEffect(() => {
    const controller = new AbortController(); setError('');
    api(`/households/${household.id}/settings`, { signal: controller.signal }).then((value) => { setData(value); setDraft(value); })
      .catch((e) => { if (e.name !== 'AbortError') setError(e.message); });
    return () => controller.abort();
  }, [household.id, retry]);
  async function save(e) {
    e.preventDefault(); setBusy(true); setError(''); setNotice('');
    try {
      const value = await api(`/households/${household.id}/settings`, { method: 'PUT', body: {
        expected_version: data.version, meal_times: draft.meal_times, grocery_purchaser: draft.grocery_purchaser,
      } });
      setData(value); setDraft(value); setNotice('Household settings saved.');
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  return <section className="household-settings"><header className="page-heading"><div><p className="eyebrow">Make it yours</p><h1>Settings</h1><p className="muted">Your household, routines, and food preferences.</p></div></header>
    {error && <p className="error" role="alert">{error} <button onClick={() => setRetry((v) => v + 1)}>Reload settings</button></p>}{notice && <p className="success" role="status">{notice}</p>}
    {!data && !error && <p role="status">Loading household settings…</p>}
    {data && <><div className="settings-grid"><section className="panel"><h2>Household members</h2><p className="muted">Tap a person on a meal card to update attendance.</p><ul className="member-list">{data.members.map((p) => <li key={p.id}><span className="member-avatar" aria-hidden="true">{p.name[0]}</span><div><strong>{p.name}</strong><small>{p.meal_slots.join(' · ')}</small></div></li>)}</ul></section>
      <section className="panel"><h2>Cook connection</h2>{data.cooks.length ? data.cooks.map((cook) => <p key={cook.id}><span className="status-dot" />{cook.name} · Connected</p>) : <p>No cook connected.</p>}<p className="hint">Your assigned cook sees confirmed meals and grocery needs.</p></section></div>
      <form className="panel" onSubmit={save}><fieldset disabled={busy}><legend>Meal timings & groceries</legend><div className="timing-grid">{Object.entries(draft.meal_times).map(([slot, value]) => <label key={slot}>{slot}<input type="time" required value={value} onChange={(e) => setDraft({ ...draft, meal_times: { ...draft.meal_times, [slot]: e.target.value } })} /></label>)}</div><p className="hint">Default times for meals without a saved time. Existing saved meals keep their serving times. {data.timezone}.</p>
      <label>Who usually shops?<select aria-label="Who usually shops?" value={draft.grocery_purchaser} onChange={(e) => setDraft({ ...draft, grocery_purchaser: e.target.value })}><option value="cook">Cook</option><option value="household">Household</option></select></label><p className="hint">Shopping happens externally. The cook records purchases; the household approves spending when required.</p><button className="primary">{busy ? 'Saving…' : 'Save household settings'}</button></fieldset></form></>}
    <details className="panel" open><summary>Dietary preferences, allergies & vegetarian days</summary><FoodPreferences household={household} /></details>
  </section>;
}
