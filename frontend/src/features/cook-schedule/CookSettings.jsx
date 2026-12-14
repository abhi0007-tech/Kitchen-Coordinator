import { useState } from 'react';
import useKitchenData from '../../lib/useKitchenData.js';

export default function CookSettings({ user, household, onSelectHousehold }) {
  const { data, error, refresh } = useKitchenData(household.id, '/settings');
  const [switchError, setSwitchError] = useState('');
  return <section className="cook-settings"><header className="home-heading"><div><p className="eyebrow">Your working kitchen</p><h1>Settings</h1><p>Your profile and connected households.</p></div></header>
    <section className="panel"><h2>Profile</h2><p><strong>{user.name}</strong></p>{user.email && <p>{user.email}</p>}<span className="badge">Assigned cook</span></section>
    <section className="panel"><h2>Connected household</h2>{user.households.filter((h) => h.role === 'cook').map((h) => <button className="household-choice" key={h.id} aria-pressed={household.id === h.id} onClick={() => { try { onSelectHousehold(h.id); } catch (e) { setSwitchError(e.message); } }}>{h.name}{h.id === household.id ? ' · Active' : ' · Switch'}</button>)}{switchError && <p className="error" role="alert">{switchError}</p>}
      {error ? <p className="error" role="alert">{error} <button onClick={refresh}>Retry household settings</button></p> : !data ? <p role="status">Loading household details…</p> : <><p>Usual grocery purchaser: <strong>{data.grocery_purchaser === 'cook' ? 'Cook' : 'Household'}</strong></p><p className="hint">Household instructions and meal timings are managed by the household.</p><p className="hint">Timezone: {data.timezone}</p></>}
    </section>
  </section>;
}
