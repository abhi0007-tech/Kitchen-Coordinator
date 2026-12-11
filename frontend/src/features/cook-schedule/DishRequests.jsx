import { useState } from 'react';
import { api } from '../../lib/api.js';
import { displayTime } from '../../lib/dates.js';
import { dayLabel } from '../../lib/weeks.js';
import { mealTitle } from '../../lib/mealPresentation.js';

export default function DishRequests({ household, inbox, openMeal, readOnly = false }) {
  const [error, setError] = useState(''), [busy, setBusy] = useState(false);
  async function review(item) {
    setBusy(true); setError('');
    try {
      await api(`/households/${household.id}/meals/${item.meal_date}/${item.slot}/dish-request/seen`, { method: 'POST', body: { expected_revision: item.request_revision } });
      inbox.refresh(); openMeal(item.meal_date, item.slot);
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }
  return <section aria-labelledby="requests-title"><div className="section-heading"><div><p className="eyebrow">From your household</p><h2 id="requests-title">{readOnly ? 'Household updates' : 'Dish requests'}</h2><p className="muted">{readOnly ? 'Open an update to see the saved meal and mark the update read.' : 'Review what they would like. Opening a request marks it read; you still choose and save the menu.'}</p></div><button onClick={inbox.refresh}>Refresh requests</button></div>
    {(inbox.error || error) && <p role="alert" className="error">{inbox.error || error} <button onClick={() => { setError(''); inbox.refresh(); }}>Retry requests</button></p>}
    {!inbox.data && !inbox.error && <p role="status">Checking household requests…</p>}
    {inbox.data && !inbox.data.items.length && <div className="panel"><h3>You’re all caught up</h3><p>No household dish requests for the upcoming meals. New requests will appear here.</p></div>}
    <div className="request-list">{inbox.data?.items.map((item) => <article className={`panel request-card${item.unread ? ' is-unread' : ''}`} key={`${item.meal_date}-${item.slot}`}><div className="section-heading"><p className="eyebrow">{dayLabel(item.meal_date)} · {mealTitle(item.slot)}</p><span className="badge">{item.unread ? 'New request' : 'Read'}</span></div><h3>{item.requested_dishes.map((r) => r.name).join(' and ') || 'Dish request withdrawn'}</h3><p>{item.portions} people · {displayTime(item.serving_time)}</p><p className="hint">{item.menu_matches_request ? 'These dishes are already on the saved menu.' : item.requested_dishes.length ? 'Your saved menu has not been changed by this request.' : 'The household cleared its choices. Your saved menu is unchanged.'}</p><button className="primary" disabled={busy} onClick={() => review(item)}>Review {item.slot} request</button></article>)}</div>
  </section>;
}
