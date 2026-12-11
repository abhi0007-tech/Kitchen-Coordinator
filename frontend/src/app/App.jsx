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
import KitchenNavigation from './KitchenNavigation.jsx';
import KitchenIcon from '../components/KitchenIcon.jsx';
import Pantry from '../features/pantry/Pantry.jsx';
import DishRequests from '../features/cook-schedule/DishRequests.jsx';
import useDishRequests from '../features/cook-schedule/useDishRequests.js';
import './workspace.css';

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
  const inbox = useDishRequests(household);
  function navigate(next) {
    setMealSelection(null);
    if (next === 'purchases') openPurchases();
    else setScreen(next);
  }
  function renderScreen() {
    switch (screen) {
      case 'today': return <DayPlan household={household} date={planDate} onDateChange={setPlanDate} openMeal={openPlanMeal} editMeal={editPlanMeal} openWeek={openWeek} />;
      case 'weekly': return <WeeklyMealPlan household={household} initialWeek={weekDate} initialDay={weekDay} onWeekChange={setWeekDate} onDayChange={setWeekDay} openMeal={(date, slot) => openPlanMeal(date, slot, 'weekly')} openGroceries={openGroceries} />;
      case 'meal': return <MealPlanDetail household={household} selection={mealSelection} selectMeal={(date, slot) => openPlanMeal(date, slot, mealSelection.origin)} editMeal={editPlanMeal} checkIngredients={checkIngredients} />;
      case 'calendar': return <MealCalendar key={`${household.id}-${calendarSelection?.date}-${calendarSelection?.slot}`} household={household} initialSelection={calendarSelection} focused={!!mealSelection} selectMeal={(date, slot) => editPlanMeal(date, slot)} checkIngredients={checkIngredients} />;
      case 'pantry': return <Pantry household={household} openGroceries={openGroceries} />;
      case 'requests': return household.role === 'cook' && <DishRequests household={household} inbox={inbox} openMeal={(date, slot) => editPlanMeal(date, slot, 'requests')} />;
      case 'overview': return <KitchenOverview household={household} navigate={navigate} openMeal={openMeal} />;
      case 'purchases': return <Purchases key={household.id} household={household} initialWindow={groceryWindow} />;
      case 'schedule': return <TodayTomorrow key={household.id} household={household} openMeal={openMeal} checkIngredients={checkIngredients} />;
      case 'ingredients':
      case 'groceries': return <Groceries key={`${household.id}-${screen}-${ingredientSelection?.date}-${ingredientSelection?.slot}`} household={household} focus={screen === 'ingredients' ? ingredientSelection : null} initialWindow={groceryWindow} openGroceries={openGroceries} openPurchases={openPurchases} onWindowChange={setGroceryWindow} />;
      default: return <FoodPreferences key={household.id} household={household} />;
    }
  }
  return <div className={`app-shell${user ? ' kitchen-app' : ''}`}>
    <a className="skip-link" href="#main-content">Skip to content</a>
    <header className="app-header"><div className="brand"><span className="brand-mark" aria-hidden="true"><svg viewBox="0 0 32 32" fill="none"><path d="M7 17h18v3a9 9 0 0 1-18 0v-3Z" stroke="currentColor" strokeWidth="2" /><path d="M5 17h22M11 12c-3-3 3-4 0-7m6 7c-3-3 3-4 0-7m6 7c-3-3 3-4 0-7" stroke="currentColor" strokeWidth="2" strokeLinecap="round" /></svg></span><span>Kitchen Coordinator</span></div>
      {user && <div className="account">{household?.role === 'cook' && <button className="notification-button" aria-label={inbox.error ? 'Cook notifications unavailable' : `Cook notifications, ${inbox.data?.unread_count || 0} unread`} onClick={() => { setScreen('requests'); inbox.refresh(); }}><KitchenIcon name="requests" /><span className="notification-label">Requests</span>{inbox.error ? <span className="request-count">!</span> : inbox.data?.unread_count > 0 && <span className="request-count">{inbox.data.unread_count}</span>}</button>}<span>{user.name}</span><button className="text-button" onClick={signOut}>Sign out</button></div>}
    </header>
    <main id="main-content">{error && <p role="alert" className="error">{error}</p>}{loading ? <p role="status">Opening your kitchen…</p> : !user ? <SignIn onSignIn={signIn} /> : household ? <div className="workspace-grid">
      <KitchenNavigation screen={screen} cook={household.role === 'cook'} unread={inbox.data?.unread_count || 0} navigate={navigate} />
      <div className="workspace-main"><div className="page-heading"><div><p className="eyebrow">{household.role === 'cook' ? 'Cook dashboard' : 'Household dashboard'}</p><h1>{household.name}</h1></div>{(household.role === 'cook' || user.households.length > 1) && <HouseholdSwitcher households={user.households} householdId={householdId} onChange={chooseHousehold} />}</div>
        <DemoBanner key={household.id} household={household} onRoleChange={(nextUser) => signIn(nextUser, true)} openMeal={openMeal} openGroceries={openGroceries} openWeekly={() => setScreen('weekly')} screen={screen} />
        {household.role === 'cook' && inbox.data?.unread_count > 0 && <span className="sr-only" role="status">{inbox.data.unread_count} new household dish requests</span>}
        <div className="screen-content" key={`${user.id}-${household.id}-${household.role}`}>{mealSelection && ['meal', 'calendar'].includes(screen) && <button className="back-to-plan" onClick={() => setScreen(screen === 'calendar' ? 'meal' : mealSelection.origin)}>{screen === 'calendar' ? 'Back to meal' : mealSelection.origin === 'weekly' ? 'Back to weekly plan' : mealSelection.origin === 'requests' ? 'Back to dish requests' : 'Back to daily plan'}</button>}{renderScreen()}</div>
      </div>
    </div> : <section className="workspace-main"><h1>Choose a household</h1><HouseholdSwitcher households={user.households} householdId={householdId} onChange={chooseHousehold} /><p>{user.households.length ? 'Choose the active household before opening its schedule or making changes.' : 'No household is assigned to this account.'}</p></section>}</main>
    <footer><span>Good meals start with a little coordination.</span><ConnectionStatus /></footer>
  </div>;
}
