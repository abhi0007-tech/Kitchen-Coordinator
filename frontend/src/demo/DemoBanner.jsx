import { useState } from 'react';
import { api } from '../lib/api.js';
import './demo.css';

export default function DemoBanner({ household, onRoleChange, openMeal, openGroceries }) {
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  if (!household.demo) return null;
  async function switchRole(role, destination) {
    setBusy(true); setError('');
    try { if (role !== household.role) onRoleChange(await api('/demo/role', { method: 'POST', body: { role } })); destination?.(); }
    catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  const { friday, saturday } = household.demo;
  return <section className="simple-demo-guide" aria-label="Your isolated demo"><div className="demo-guide-toolbar"><span className="demo-label">Your demo kitchen</span><div className="demo-role-switch" aria-label="Demo role"><button disabled={busy} aria-pressed={household.role === 'household'} onClick={() => switchRole('household')}>Household</button><button disabled={busy} aria-pressed={household.role === 'cook'} onClick={() => switchRole('cook')}>Cook</button></div><button className="text-button" disabled={busy} onClick={() => openMeal(saturday, null)}>Open Saturday</button></div>
    <details><summary>Try the two-minute walkthrough</summary><p className="demo-dates">Friday {friday} · Saturday {saturday}. Your session has its own household and cook.</p>{household.demo.member_count === 3 ? <ol><li><strong>Home:</strong> three household members; Rahul is out for dinner. Lunch is waiting for dishes.</li><li><strong>My Cook:</strong> review the pending dal grocery request, then switch to Cook to record the purchase and receipt.</li><li><strong>Birthday:</strong> open Saturday to see Meera's vegetarian birthday dinner for six, including three guests.</li></ol> : (<ol><li><strong>Household:</strong> open Saturday. Use the assistant’s Saturday example, review 12 people and vegetarian dishes, then confirm.</li><li><strong>Cook:</strong> open Saturday to see dal tadka and jeera rice. Open Groceries: rice to buy is 250 g.</li><li><strong>Household:</strong> open dinner’s People &amp; dietary needs. Change eight additional guests to six. Cook now sees 10 people and 100 g rice to buy.</li><li><strong>Cook:</strong> mark a meal completed. Both roles see its saved status after refresh.</li></ol>)}<div className="button-row"><button disabled={busy} onClick={() => switchRole('household', () => openMeal(saturday, null))}>Start Saturday example</button><button disabled={busy} onClick={() => switchRole('cook', () => openGroceries({ start: friday, end: saturday }))}>See demo groceries</button></div><p className="hint">Demo AI uses labelled offline examples. Nothing changes until you confirm. Real dates outside the demo use the household’s timezone.</p></details>
    {error && <p className="error" role="alert">{error}</p>}
  </section>;
}
