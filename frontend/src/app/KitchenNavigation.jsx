import KitchenIcon from '../components/KitchenIcon.jsx';

export default function KitchenNavigation({ screen, cook, navigate }) {
  const items = cook ? [['today', 'Home'], ['upcoming', 'Upcoming'], ['groceries', 'Groceries'], ['requests', 'Requests'], ['settings', 'Settings']] : [['today', 'Home'], ['weekly', 'Calendar'], ['my-cook', 'My Cook'], ['settings', 'Settings']];
  return <nav className="kitchen-navigation" aria-label="Kitchen screens"><p className="sidebar-label">Your kitchen</p><div className="tabs" style={{ '--nav-count': items.length }}>{items.map(([key, label]) => <button key={key} aria-current={screen === key ? 'page' : undefined} onClick={() => navigate(key)}><KitchenIcon name={key} /><span>{label}</span></button>)}</div><div className="sidebar-note"><strong>Good meals.<br />Less back-and-forth.</strong><p>{cook ? 'The confirmed household meals and what you need to prepare them.' : 'Choose what sounds good. Your cook sees the same plan.'}</p></div></nav>;
}
