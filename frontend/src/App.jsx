import { useEffect, useState } from 'react';
import { api } from './api.js';
import SignIn from './SignIn.jsx';
import ConnectionStatus from './ConnectionStatus.jsx';
import FoodPreferences from './FoodPreferences.jsx';

export default function App() {
  const [user, setUser] = useState(null), [loading, setLoading] = useState(true), [error, setError] = useState('');
  const [screen, setScreen] = useState('preferences');
  const [selection, setSelection] = useState(null), [focus, setFocus] = useState(null), [groceryWindow, setGroceryWindow] = useState(null);
  function signedIn(value) { setUser(value); setScreen('preferences'); setError(''); }
  useEffect(() => {
    let active = true;
    api('/auth/me').then((value) => { if (active) signedIn(value); }).catch((e) => { if (active && e.status !== 401) setError(e.message); }).finally(() => { if (active) setLoading(false); });
    function expired() { setUser(null); setError('Your session expired. Please sign in again.'); }
    window.addEventListener('session-expired', expired);
    return () => { active = false; window.removeEventListener('session-expired', expired); };
  }, []);
  async function signOut() {
    try { await api('/auth/logout', { method: 'POST', body: {} }); setUser(null); setError(''); }
    catch (e) { setError(e.message); }
  }
  function openMeal(date, slot) { setSelection({ date, slot }); setScreen('calendar'); }
  function checkIngredients(date, slot, start, end) {  }
  function openGroceries(value) { if (value) setGroceryWindow(value); setFocus(null); setScreen('groceries'); }
  function openPurchases(value) { if (value) setGroceryWindow(value); setScreen('purchases'); }
  const household = user?.households[0];
  return <div className="app-shell">
    <header className="app-header"><strong>Kitchen Coordinator</strong>{user && <div className="account"><span>{user.name}</span><button onClick={signOut}>Sign out</button></div>}</header>
    <main>{error && <p role="alert" className="error">{error}</p>}{loading ? <p role="status">Opening your kitchen...</p> : !user ? <SignIn onSignIn={signedIn} /> : household ? <>
      <h1>{household.name}</h1><nav className="tabs" aria-label="Kitchen screens"><button aria-current={screen === 'preferences' ? 'page' : undefined} onClick={() => { setScreen('preferences'); setFocus(null); }}>Food preferences</button></nav>
      <div key={user.id}>{screen === 'preferences' && <FoodPreferences key={household.id} household={household} />}</div>
    </> : <p>No household is assigned to this account.</p>}</main>
    <footer><span>Kitchen Coordinator</span><ConnectionStatus /></footer>
  </div>;
}
