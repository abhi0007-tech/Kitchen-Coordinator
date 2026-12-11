import KitchenIcon from '../components/KitchenIcon.jsx';

export default function KitchenNavigation({ screen, cook, unread, navigate }) {
  return <nav className="kitchen-navigation" aria-label="Kitchen screens"><p className="sidebar-label">Your kitchen</p>
    <div className="tabs">{[['today', 'Today'], ['weekly', 'Weekly plan'], ['pantry', 'Pantry'], ['groceries', 'Groceries']].map(([key, label]) => <button key={key} aria-current={screen === key || key === 'groceries' && screen === 'ingredients' ? 'page' : undefined} onClick={() => navigate(key)}><KitchenIcon name={key} /><span>{label}</span></button>)}</div>
    {cook && <button className="sidebar-request-link" aria-current={screen === 'requests' ? 'page' : undefined} onClick={() => navigate('requests')}><KitchenIcon name="requests" /><span>Dish requests</span>{unread > 0 && <span className="request-count">{unread}</span>}</button>}
    <details className="more-tools" key={screen} open={['calendar', 'schedule', 'preferences', 'purchases', 'overview'].includes(screen)}><summary>More kitchen tools</summary><div className="button-row">{[['calendar', 'Meal calendar'], ['schedule', 'Today & Tomorrow'], ['preferences', 'Food preferences'], ['purchases', 'Purchases & deliveries'], ['overview', 'Start here']].map(([key, label]) => <button key={key} aria-current={screen === key ? 'page' : undefined} onClick={() => navigate(key)}>{label}</button>)}</div></details>
    <div className="sidebar-note"><strong>A little planning.<br />A calmer kitchen.</strong><p>One shared plan for your household and cook.</p></div>
  </nav>;
}
