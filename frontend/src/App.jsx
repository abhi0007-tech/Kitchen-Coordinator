import { useEffect, useState } from 'react';
import { api } from './api.js';
import SignIn from './SignIn.jsx';
import ConnectionStatus from './ConnectionStatus.jsx';
import FoodPreferences from './FoodPreferences.jsx';
import MealCalendar from './MealCalendar.jsx';
import TodayTomorrow from './TodayTomorrow.jsx';
import Groceries, { nextDate } from './Groceries.jsx';
import Purchases from './Purchases.jsx';

export default function App() {
  const [user, setUser] = useState(null), [loading, setLoading] = useState(true), [error, setError] = useState('');
  const [screen, setScreen] = useState('calendar');
  const [selection, setSelection] = useState(null), [focus, setFocus] = useState(null), [groceryWindow, setGroceryWindow] = useState(null);
  function signedIn(value) { setUser(value); setScreen('calendar'); setError(''); }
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
  function checkIngredients(date, slot, start, end) { setFocus({ date, slot }); setGroceryWindow(start && end ? { start, end } : { start: date, end: nextDate(date) }); setScreen('groceries'); }
  function openGroceries(value) { if (value) setGroceryWindow(value); setFocus(null); setScreen('groceries'); }
  function openPurchases(value) { if (value) setGroceryWindow(value); setScreen('purchases'); }
  const household = user?.households[0];
  return <div className="app-shell">
    <header className="app-header"><strong>Kitchen Coordinator</strong>{user && <div className="account"><span>{user.name}</span><button onClick={signOut}>Sign out</button></div>}</header>
    <main>{error && <p role="alert" className="error">{error}</p>}{loading ? <p role="status">Opening your kitchen...</p> : !user ? <SignIn onSignIn={signedIn} /> : household ? <>
      <h1>{household.name}</h1><nav className="tabs" aria-label="Kitchen screens"><button aria-current={screen === 'calendar' ? 'page' : undefined} onClick={() => { setScreen('calendar'); setFocus(null); }}>Meal calendar</button><button aria-current={screen === 'schedule' ? 'page' : undefined} onClick={() => { setScreen('schedule'); setFocus(null); }}>Today & Tomorrow</button><button aria-current={screen === 'preferences' ? 'page' : undefined} onClick={() => { setScreen('preferences'); setFocus(null); }}>Food preferences</button><button aria-current={screen === 'groceries' ? 'page' : undefined} onClick={() => { setScreen('groceries'); setFocus(null); }}>Groceries</button><button aria-current={screen === 'purchases' ? 'page' : undefined} onClick={() => { setScreen('purchases'); setFocus(null); }}>Purchases & deliveries</button></nav>
      <div key={user.id}>{screen === 'preferences' && <FoodPreferences key={household.id} household={household} />}{screen === 'calendar' && <MealCalendar key={`${household.id}-${selection?.date}-${selection?.slot}`} household={household} initialSelection={selection} checkIngredients={checkIngredients} />}{screen === 'schedule' && <TodayTomorrow key={household.id} household={household} openMeal={openMeal} checkIngredients={checkIngredients} />}{screen === 'groceries' && <Groceries key={`${household.id}-${focus?.date}-${focus?.slot}`} household={household} focus={focus} initialWindow={groceryWindow} openGroceries={openGroceries} openPurchases={openPurchases} onWindowChange={setGroceryWindow} />}{screen === 'purchases' && <Purchases key={household.id} household={household} initialWindow={groceryWindow} />}</div>
    </> : <p>No household is assigned to this account.</p>}</main>
    <footer><span>Kitchen Coordinator</span><ConnectionStatus /></footer>
  </div>;
}
