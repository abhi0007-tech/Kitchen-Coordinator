import { useEffect, useRef, useState } from 'react';
import { api } from '../lib/api.js';
import { initialGroceryWindow } from '../demo/navigation.js';
import { initialHouseholdId, readHouseholdSelection, rememberHousehold } from '../lib/households.js';
import { watchMemberships } from '../lib/membershipWatcher.js';
import HouseholdSwitcher from '../features/households/HouseholdSwitcher.jsx';
import SignIn from '../features/auth/SignIn.jsx';
import ConnectionStatus from '../components/ConnectionStatus.jsx';
import KitchenIcon from '../components/KitchenIcon.jsx';
import KitchenNavigation from './KitchenNavigation.jsx';
import HouseholdHome from '../features/meal-planning/HouseholdHome.jsx';
import HouseholdCalendar from '../features/meal-planning/HouseholdCalendar.jsx';
import HouseholdSettings from '../features/households/HouseholdSettings.jsx';
import MyCook from '../features/households/MyCook.jsx';
import CookHome from '../features/cook-schedule/CookHome.jsx';
import Upcoming from '../features/cook-schedule/Upcoming.jsx';
import CookSettings from '../features/cook-schedule/CookSettings.jsx';
import DishRequests from '../features/cook-schedule/DishRequests.jsx';
import CookGroceries from '../features/groceries/CookGroceries.jsx';
import Purchases from '../features/groceries/Purchases.jsx';
import DemoBanner from '../demo/DemoBanner.jsx';
import useDishRequests from '../features/cook-schedule/useDishRequests.js';
import './workspace.css';
import './submission.css';
import './cook.css';

export default function App() {
  const [user, setUser] = useState(null), [loading, setLoading] = useState(true);
  const [householdId, setHouseholdId] = useState(null), [screen, setScreen] = useState('today');
  const [planDate, setPlanDate] = useState(null), [selectedSlot, setSelectedSlot] = useState(null);
  const [weekDay, setWeekDay] = useState(null);
  const [groceryWindow, setGroceryWindow] = useState(null), [error, setError] = useState('');
  const [purchaseToolsOpen, setPurchaseToolsOpen] = useState(false);
  const activeHousehold = useRef(null);
  function resetNavigation(home) {
    setScreen('today'); setPlanDate(null); setSelectedSlot(null); setWeekDay(null);
    setGroceryWindow(initialGroceryWindow(home));
    setPurchaseToolsOpen(false);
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
  function openMeal(date, slot) { setPlanDate(date); setSelectedSlot(slot); setScreen('today'); }
  function openWeek(date) { if (date) setWeekDay(date); setScreen('weekly'); }
  function openGroceries(window) { if (window) setGroceryWindow(window); setScreen('groceries'); }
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
  const cook = household?.role === 'cook';
  const current = (cook ? ['today', 'upcoming', 'groceries', 'requests', 'settings'] : ['today', 'weekly', 'my-cook', 'settings']).includes(screen) ? screen : 'today';
  function navigate(next) { setSelectedSlot(null); setScreen(next); }
  function showUpdates() {
    setScreen('requests'); inbox.refresh();
  }
  function renderScreen() {
    if (current === 'groceries' && cook) return <><CookGroceries household={household} initialWindow={groceryWindow} onWindowChange={setGroceryWindow} /><details className="panel" onToggle={(e) => setPurchaseToolsOpen(e.currentTarget.open)}><summary>Party purchases & advanced delivery corrections</summary>{purchaseToolsOpen && <Purchases household={household} initialWindow={groceryWindow} />}</details></>;
    if (current === 'upcoming' && cook) return <Upcoming household={household} openMeal={openMeal} />;
    if (current === 'requests' && cook) return <section><h1>Requests</h1><DishRequests household={household} inbox={inbox} openMeal={openMeal} readOnly /></section>;
    if (current === 'settings' && cook) return <CookSettings user={user} household={household} onSelectHousehold={chooseHousehold} />;
    if (current === 'settings' && !cook) return <HouseholdSettings household={household} />;
    if (current === 'my-cook' && !cook) return <MyCook household={household} />;
    if (current === 'weekly' && !cook) return <HouseholdCalendar household={household} initialDate={weekDay || planDate} onDateChange={setWeekDay} openMeal={openMeal} />;
    if (cook) return <CookHome household={household} date={planDate} onDateChange={(date) => { setPlanDate(date); setSelectedSlot(null); }} selectedSlot={selectedSlot} onSelectSlot={setSelectedSlot} openGroceries={openGroceries} window={groceryWindow} />;
    return <HouseholdHome household={household} user={user} date={planDate} onDateChange={(date) => { setPlanDate(date); setSelectedSlot(null); }} selectedSlot={selectedSlot} onSelectSlot={setSelectedSlot} openWeek={openWeek} openGroceries={openGroceries} openCook={() => setScreen('my-cook')} inbox={inbox} />;
  }
  return <div className={`app-shell${user ? ' kitchen-app' : ''}`}>
    <a className="skip-link" href="#main-content">Skip to content</a>
    <header className="app-header"><div className="brand"><span className="brand-mark" aria-hidden="true"><KitchenIcon name="dinner" /></span><span>Kitchen Coordinator</span></div>
      {user && <div className="account">{cook && <button className="notification-button" aria-label={inbox.error ? 'Cook notifications unavailable' : `Cook notifications, ${inbox.data?.unread_count || 0} unread`} onClick={showUpdates}><KitchenIcon name="requests" /><span className="notification-label">Updates</span>{inbox.error ? <span className="request-count">!</span> : inbox.data?.unread_count > 0 && <span className="request-count">{inbox.data.unread_count}</span>}</button>}<span>{user.name}</span><button className="text-button" onClick={signOut}>Sign out</button></div>}
    </header>
    <main id="main-content">{error && <p role="alert" className="error">{error}</p>}{loading ? <p role="status">Opening your kitchen…</p> : !user ? <SignIn onSignIn={signIn} /> : household ? <div className="workspace-grid">
      <KitchenNavigation screen={current} cook={cook} navigate={navigate} />
      <div className="workspace-main"><div className="workspace-context"><span>{household.name}</span>{(cook || user.households.length > 1) && <HouseholdSwitcher households={user.households} householdId={householdId} onChange={chooseHousehold} />}</div>
        <DemoBanner key={household.id} household={household} onRoleChange={(nextUser) => signIn(nextUser, true)} openMeal={openMeal} openGroceries={openGroceries} openWeekly={() => setScreen('weekly')} screen={current} />
        <div className="screen-content" key={`${user.id}-${household.id}-${household.role}`}>{renderScreen()}</div>
      </div>
    </div> : <section className="workspace-main"><h1>Choose a household</h1><HouseholdSwitcher households={user.households} householdId={householdId} onChange={chooseHousehold} /><p>{user.households.length ? 'Choose your household to open the cooking plan.' : 'No household is assigned to this account.'}</p></section>}</main>
    <footer><span>Choose a meal. Let your cook take it from here.</span><ConnectionStatus /></footer>
  </div>;
}
