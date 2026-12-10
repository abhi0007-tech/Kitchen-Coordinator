import { useEffect, useRef, useState } from 'react';

import { nextDate } from '../lib/dates.js';
import { api } from '../lib/api.js';
import ConnectionStatus from '../components/ConnectionStatus.jsx';
import HouseholdSwitcher from '../features/households/HouseholdSwitcher.jsx';
import { initialHouseholdId, readHouseholdSelection, rememberHousehold } from '../lib/households.js';
import { watchMemberships } from '../lib/membershipWatcher.js';
import FoodPreferences from '../features/meal-planning/FoodPreferences.jsx';
import MealCalendar from '../features/meal-planning/MealCalendar.jsx';
import WeeklyMealPlan from '../features/meal-planning/WeeklyMealPlan.jsx';
import DayPlan from '../features/meal-planning/DayPlan.jsx';
import MealPlanDetail from '../features/meal-planning/MealPlanDetail.jsx';
import { weekStart } from '../lib/weeks.js';
import SignIn from '../features/auth/SignIn.jsx';
import TodayTomorrow from '../features/cook-schedule/TodayTomorrow.jsx';
import Groceries from '../features/groceries/Groceries.jsx';
import Purchases from '../features/groceries/Purchases.jsx';
import DemoBanner from '../demo/DemoBanner.jsx';
import { initialMealSelection, initialGroceryWindow } from '../demo/navigation.js';
import KitchenOverview from './KitchenOverview.jsx';

export default function App() {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [householdId, setHouseholdId] = useState(null);
  const [screen, setScreen] = useState('today');
  const [planDate, setPlanDate] = useState(null);
  const [weekDate, setWeekDate] = useState(null);
  const [weekDay, setWeekDay] = useState(null);
  const [mealSelection, setMealSelection] = useState(null);
  const [calendarSelection, setCalendarSelection] = useState(null);
  const [ingredientSelection, setIngredientSelection] = useState(null);
  const [groceryWindow, setGroceryWindow] = useState(null);
  const [error, setError] = useState('');
  const activeHousehold = useRef(null);
  function resetNavigation(home) {
    setScreen('today'); setPlanDate(null); setWeekDate(null); setWeekDay(null); setMealSelection(null);
    setCalendarSelection(initialMealSelection(home)); setIngredientSelection(null);
    setGroceryWindow(initialGroceryWindow(home));
  }
  function selectHousehold(home, userId) {
    activeHousehold.current = home ? { id: home.id, role: home.role } : null;
    setHouseholdId(home?.id ?? null); rememberHousehold(userId, home?.id ?? null);
    resetNavigation(home);
  }
  function signIn(nextUser, preservePlan = false) {
    const id = initialHouseholdId(nextUser, readHouseholdSelection(nextUser.id));
    const home = nextUser.households.find((home) => home.id === id);
    setUser(nextUser);
    if (preservePlan && home?.demo && activeHousehold.current?.id === home.id) {
      activeHousehold.current = { id: home.id, role: home.role };
      setHouseholdId(home.id); rememberHousehold(nextUser.id, home.id);
    } else selectHousehold(home, nextUser.id);
    setError('');
  }
  function chooseHousehold(id) {
    selectHousehold(user.households.find((home) => home.id === id), user.id); setError('');
  }
  function openMeal(date, slot) { setMealSelection(null); setCalendarSelection({ date, slot }); setScreen('calendar'); }
  function openPlanMeal(date, slot, origin = 'today') { setMealSelection({ date, slot, origin }); setScreen('meal'); }
  function editPlanMeal(date, slot, origin = mealSelection?.origin || 'today') {
    setMealSelection({ date, slot, origin }); setCalendarSelection({ date, slot }); setScreen('calendar');
  }
  function openWeek(date) { if (date) { setWeekDate(weekStart(date)); setWeekDay(date); } setScreen('weekly'); }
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
    function expired() { activeHousehold.current = null; setUser(null); setHouseholdId(null); setError('Your session expired. Please sign in again.'); }
    window.addEventListener('session-expired', expired);
    return () => { active = false; window.removeEventListener('session-expired', expired); };
  }, []);
  useEffect(() => {
    if (!user) return;
    const userId = user.id;
    function lost(householdId) {
      if (activeHousehold.current?.id === householdId) {
        selectHousehold(null, userId);
        setError('Your access to this household has ended. Choose an available household.');
      }
      setUser((current) => current?.id === userId ? { ...current, households: current.households.filter((home) => home.id !== householdId) } : current);
    }
    const watcher = watchMemberships({
      userId,
      onUpdate(nextUser) {
        const previous = activeHousehold.current;
        const home = nextUser.households.find((item) => item.id === previous?.id);
        setUser(nextUser);
        if (previous && !home) lost(previous.id);
        else if (home && home.role !== previous.role) {
          selectHousehold(home, userId);
          setError('Your household permissions changed. The current view has been refreshed.');
        }
      },
      onRevoked: lost,
      onExpired: () => window.dispatchEvent(new Event('session-expired')),
    });
    return watcher.stop;
  }, [user?.id]);
  async function signOut() {
    try { await api('/auth/logout', { method: 'POST', body: {} }); activeHousehold.current = null; setUser(null); setHouseholdId(null); setError(''); }
    catch (error) { setError(error.message); }
  }
  const household = user?.households.find((item) => item.id === householdId);
  return <div className={`app-shell${user ? ' kitchen-app' : ''}`}>
    <a className="skip-link" href="#main-content">Skip to content</a>
    <header className="app-header"><div className="brand"><span className="brand-mark" aria-hidden="true"><svg viewBox="0 0 32 32" fill="none"><path d="M7 17h18v3a9 9 0 0 1-18 0v-3Z" stroke="currentColor" strokeWidth="2" /><path d="M5 17h22M11 12c-3-3 3-4 0-7m6 7c-3-3 3-4 0-7m6 7c-3-3 3-4 0-7" stroke="currentColor" strokeWidth="2" strokeLinecap="round" /></svg></span><span>Kitchen Coordinator</span></div>{user && <div className="account"><span>{user.name}</span><button className="text-button" onClick={signOut}>Sign out</button></div>}</header>
    <main id="main-content">{error && <p role="alert" className="error">{error}</p>}{loading ? <p role="status">Opening your kitchen…</p> : !user ? <SignIn onSignIn={signIn} /> : <>
      <div className="page-heading"><div><p className="eyebrow">{household ? household.role === 'cook' ? 'Cook dashboard' : 'Household dashboard' : 'Select your kitchen'}</p><h1>{household?.name || 'Choose a household'}</h1></div>
        {(!household || household.role === 'cook' || user.households.length > 1) && <HouseholdSwitcher households={user.households} householdId={householdId} onChange={chooseHousehold} />}
      </div>
      {household ? <>
      <DemoBanner key={household.id} household={household} onRoleChange={(nextUser) => signIn(nextUser, true)} openMeal={openMeal} openGroceries={openGroceries} openWeekly={() => setScreen('weekly')} screen={screen} />
      <nav className="kitchen-navigation" aria-label="Kitchen screens"><div className="tabs">{[['today', 'Today'], ['weekly', 'Weekly plan'], ['calendar', 'Meal calendar'], ['groceries', 'Groceries']].map(([key, label]) => <button key={key} aria-current={(screen === key || key === 'groceries' && screen === 'ingredients') ? 'page' : undefined} onClick={() => { setMealSelection(null); setScreen(key); }}>{label}</button>)}</div><details className="more-tools" key={screen} open={['schedule', 'preferences', 'purchases'].includes(screen)}><summary>More kitchen tools</summary><div className="button-row"><button aria-current={screen === 'schedule' ? 'page' : undefined} onClick={() => setScreen('schedule')}>Today &amp; Tomorrow</button><button aria-current={screen === 'overview' ? 'page' : undefined} onClick={() => setScreen('overview')}>Start here</button><button aria-current={screen === 'preferences' ? 'page' : undefined} onClick={() => setScreen('preferences')}>Food preferences</button><button aria-current={screen === 'purchases' ? 'page' : undefined} onClick={() => openPurchases()}>Purchases & deliveries</button></div></details></nav>
      <div className="screen-content" key={`${user.id}-${household.id}-${household.role}`}>{mealSelection && ['meal', 'calendar'].includes(screen) && <button className="back-to-plan" onClick={() => setScreen(screen === 'calendar' ? 'meal' : mealSelection.origin)}>{screen === 'calendar' ? 'Back to meal' : mealSelection.origin === 'weekly' ? 'Back to weekly plan' : 'Back to daily plan'}</button>}{screen === 'today' ? <DayPlan household={household} date={planDate} onDateChange={setPlanDate} openMeal={openPlanMeal} editMeal={editPlanMeal} openWeek={openWeek} /> : screen === 'meal' ? <MealPlanDetail household={household} selection={mealSelection} editMeal={editPlanMeal} checkIngredients={checkIngredients} /> : screen === 'weekly' ? <WeeklyMealPlan household={household} initialWeek={weekDate} initialDay={weekDay} onWeekChange={setWeekDate} onDayChange={setWeekDay} openMeal={(date, slot) => openPlanMeal(date, slot, 'weekly')} openGroceries={openGroceries} /> : screen === 'overview' ? <KitchenOverview household={household} navigate={setScreen} openMeal={openMeal} /> : screen === 'purchases' ? <Purchases key={household.id} household={household} initialWindow={groceryWindow} /> : screen === 'calendar' ? <MealCalendar key={`${household.id}-${calendarSelection?.date}-${calendarSelection?.slot}`} household={household} initialSelection={calendarSelection} focused={!!mealSelection} checkIngredients={checkIngredients} /> : screen === 'schedule' ? <TodayTomorrow key={household.id} household={household} openMeal={openMeal} checkIngredients={checkIngredients} /> : ['groceries', 'ingredients'].includes(screen) ? <Groceries key={`${household.id}-${screen}-${ingredientSelection?.date}-${ingredientSelection?.slot}`} household={household} focus={screen === 'ingredients' ? ingredientSelection : null} initialWindow={groceryWindow} openGroceries={openGroceries} openPurchases={openPurchases} onWindowChange={setGroceryWindow} /> : <FoodPreferences key={household.id} household={household} />}</div>
    </> : <p>{user.households.length ? 'Choose the active household before opening its schedule or making changes.' : 'No household is assigned to this account.'}</p>}</>}</main>
    <footer><span>Good meals start with a little coordination.</span><ConnectionStatus /></footer>
  </div>;
}
