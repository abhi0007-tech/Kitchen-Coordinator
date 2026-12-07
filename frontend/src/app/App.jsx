import { useEffect, useState } from 'react';

import { nextDate } from '../lib/dates.js';
import { api } from '../lib/api.js';
import ConnectionStatus from '../components/ConnectionStatus.jsx';
import FoodPreferences from '../features/meal-planning/FoodPreferences.jsx';
import MealCalendar from '../features/meal-planning/MealCalendar.jsx';
import SignIn from '../features/auth/SignIn.jsx';
import TodayTomorrow from '../features/cook-schedule/TodayTomorrow.jsx';
import Groceries from '../features/groceries/Groceries.jsx';
import Purchases from '../features/groceries/Purchases.jsx';
import DemoBanner from '../demo/DemoBanner.jsx';
import { initialMealSelection, initialGroceryWindow } from '../demo/navigation.js';

export default function App() {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [householdId, setHouseholdId] = useState(null);
  const [screen, setScreen] = useState('calendar');
  const [calendarSelection, setCalendarSelection] = useState(null);
  const [ingredientSelection, setIngredientSelection] = useState(null);
  const [groceryWindow, setGroceryWindow] = useState(null);
  const [error, setError] = useState('');
  function signIn(nextUser) { const home = nextUser.households[0]; setUser(nextUser); setHouseholdId(home?.id ?? null); setScreen(home?.role === 'cook' ? 'schedule' : 'calendar'); setCalendarSelection(initialMealSelection(home)); setIngredientSelection(null); setGroceryWindow(initialGroceryWindow(home)); setError(''); }
  function openMeal(date, slot) { setCalendarSelection({ date, slot }); setScreen('calendar'); }
  function checkIngredients(date, slot, start, end) {
    setIngredientSelection({ date, slot });
    setGroceryWindow(start && end ? { start, end } : groceryWindow && groceryWindow.start <= date && groceryWindow.end >= date ? groceryWindow : { start: date, end: nextDate(date) });
    setScreen('ingredients');
  }
  function openGroceries(window) { if (window) setGroceryWindow(window); setScreen('groceries'); }
  function openPurchases(window) { if (window) setGroceryWindow(window); setScreen('purchases'); }
  useEffect(() => {
    let active = true;
    api('/auth/me').then((data) => { if (active) signIn(data); })
      .catch((error) => { if (active && error.status !== 401) setError(error.message); })
      .finally(() => { if (active) setLoading(false); });
    function expired() { setUser(null); setHouseholdId(null); setError('Your session expired. Please sign in again.'); }
    window.addEventListener('session-expired', expired);
    return () => { active = false; window.removeEventListener('session-expired', expired); };
  }, []);
  async function signOut() {
    try { await api('/auth/logout', { method: 'POST', body: {} }); setUser(null); setHouseholdId(null); setError(''); }
    catch (error) { setError(error.message); }
  }
  const household = user?.households.find((item) => item.id === householdId);
  return <div className="app-shell">
    <header className="app-header"><div className="brand"><span className="brand-mark" aria-hidden="true"><svg viewBox="0 0 32 32" fill="none"><path d="M7 17h18v3a9 9 0 0 1-18 0v-3Z" stroke="currentColor" strokeWidth="2" /><path d="M5 17h22M11 12c-3-3 3-4 0-7m6 7c-3-3 3-4 0-7m6 7c-3-3 3-4 0-7" stroke="currentColor" strokeWidth="2" strokeLinecap="round" /></svg></span><span>Kitchen Coordinator</span></div>{user && <div className="account"><span>{user.name}</span><button className="text-button" onClick={signOut}>Sign out</button></div>}</header>
    <main>{error && <p role="alert" className="error">{error}</p>}{loading ? <p role="status">Opening your kitchen…</p> : !user ? <SignIn onSignIn={signIn} /> : household ? <>
      <div className="page-heading"><div><p className="eyebrow">{household.role === 'cook' ? 'Cook dashboard' : 'Household dashboard'}</p><h1>{household.name}</h1></div>{user.households.length > 1 && <label>Household<select value={householdId} onChange={(e) => { setHouseholdId(Number(e.target.value)); setCalendarSelection(null); setIngredientSelection(null); setGroceryWindow(null); setScreen('schedule'); }}>{user.households.map((home) => <option key={home.id} value={home.id}>{home.name}</option>)}</select></label>}</div>
      <DemoBanner key={household.id} household={household} onRoleChange={signIn} openMeal={openMeal} openGroceries={openGroceries} />
      <nav className="tabs" aria-label="Kitchen screens"><button aria-current={screen === 'schedule' ? 'page' : undefined} onClick={() => setScreen('schedule')}>Today & Tomorrow</button><button aria-current={screen === 'calendar' ? 'page' : undefined} onClick={() => setScreen('calendar')}>Meal calendar</button><button aria-current={screen === 'preferences' ? 'page' : undefined} onClick={() => setScreen('preferences')}>Food preferences</button><button aria-current={['groceries', 'ingredients'].includes(screen) ? 'page' : undefined} onClick={() => openGroceries()}>Groceries</button><button aria-current={screen === 'purchases' ? 'page' : undefined} onClick={() => openPurchases()}>Purchases & deliveries</button></nav>
      <div key={user.id}>{screen === 'purchases' ? <Purchases key={household.id} household={household} initialWindow={groceryWindow} /> : screen === 'calendar' ? <MealCalendar key={`${household.id}-${calendarSelection?.date}-${calendarSelection?.slot}`} household={household} initialSelection={calendarSelection} checkIngredients={checkIngredients} /> : screen === 'schedule' ? <TodayTomorrow key={household.id} household={household} openMeal={openMeal} checkIngredients={checkIngredients} /> : ['groceries', 'ingredients'].includes(screen) ? <Groceries key={`${household.id}-${screen}-${ingredientSelection?.date}-${ingredientSelection?.slot}`} household={household} focus={screen === 'ingredients' ? ingredientSelection : null} initialWindow={groceryWindow} openGroceries={openGroceries} openPurchases={openPurchases} onWindowChange={setGroceryWindow} /> : <FoodPreferences key={household.id} household={household} />}</div>
    </> : <p>No household is assigned to this account.</p>}</main>
    <footer><span>Good meals start with a little coordination.</span><ConnectionStatus /></footer>
  </div>;
}
