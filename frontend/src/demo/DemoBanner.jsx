import { useState } from 'react';

import { api } from '../lib/api.js';
import './demo.css';

export default function DemoBanner({ household, onRoleChange, openMeal, openGroceries }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  if (!household.demo) return null;
  const { friday, saturday } = household.demo;
  async function switchRole(role) {
    setBusy(true); setError('');
    try { onRoleChange(await api('/demo/role', { method: 'POST', body: { role } })); }
    catch (error) { setError(error.message); }
    finally { setBusy(false); }
  }
  return <section className="panel demo-banner" aria-label="Your isolated demo">
    <p><strong>Your private demo kitchen</strong> · four household diners, one assigned cook. Scenario: Friday {friday} and Saturday {saturday} ({household.timezone}).</p>
    <div className="button-row" aria-label="Demo role">
      <button disabled={busy} aria-pressed={household.role === 'household'} onClick={() => switchRole('household')}>Household</button>
      <button disabled={busy} aria-pressed={household.role === 'cook'} onClick={() => switchRole('cook')}>Cook</button>
    </div>
    <div className="button-row">
      <button onClick={() => openMeal(friday, 'dinner')}>Friday dinner</button>
      <button onClick={() => openMeal(saturday, 'dinner')}>Saturday dinner</button>
      <button onClick={() => openGroceries({ start: friday, end: saturday })}>Friday & Saturday groceries</button>
    </div>
    <p className="hint">Start with Saturday dinner and “Use Saturday example.” Requests in this demo use the scenario's Thursday for relative dates. The calendar and “Use household today” still use the real date. Offline demo responses are labelled in the assistant.</p>
    {error && <p role="alert" className="error">{error}</p>}
  </section>;
}
