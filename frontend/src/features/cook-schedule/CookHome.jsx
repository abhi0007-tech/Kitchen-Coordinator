import { useState } from 'react';
import useKitchenData from '../../lib/useKitchenData.js';
import { moveDays, dayLabel } from '../../lib/weeks.js';
import CookMealCard from './CookMealCard.jsx';

export default function CookHome({ household, date, onDateChange, selectedSlot, onSelectSlot, openGroceries, window }) {
  const { data, error, refresh } = useKitchenData(household.id, `/schedule${date ? `?start_date=${date}` : ''}`);
  const [notice, setNotice] = useState('');
  const day = data?.days[0];
  function saved(message) { setNotice(message); refresh(); }
  return <section className="simple-home cook-home"><header className="home-heading"><div><p className="eyebrow">Your kitchen, one meal at a time</p><h1>Cooking plan</h1><p>Check what’s needed, cook, and mark the meal completed.</p></div></header>
    <div className="home-date-bar"><div><h2>{day?.label || 'Today'}’s meals</h2>{day && <p>{dayLabel(day.date)}</p>}</div><div className="day-toggle" aria-label="Meal day"><button aria-pressed={!date || date === data?.today} onClick={() => onDateChange(null)}>Today</button><button disabled={!data} aria-pressed={!!date && date === moveDays(data?.today || '2000-01-01', 1)} onClick={() => onDateChange(moveDays(data.today, 1))}>Tomorrow</button></div>
      <label className="home-date-input">View date<input type="date" value={day?.date || ''} onChange={(e) => { if (e.target.value) onDateChange(e.target.value); }} /></label>
      <div className="button-row"><button aria-label="Previous day" disabled={!day} onClick={() => onDateChange(moveDays(day.date, -1))}>←</button><button aria-label="Next day" disabled={!day} onClick={() => onDateChange(moveDays(day.date, 1))}>→</button></div></div>
    {notice && <p className="success" role="status">{notice}</p>}
    {error ? <p role="alert" className="error">Could not load your meals. {error} <button onClick={refresh}>Retry meals</button></p> : !day ? <p role="status">Loading your meals…</p> : <div className="simple-meals cook-meals" role="region" aria-label="Daily meals">{day.meals.map((meal) => <CookMealCard key={`${meal.meal_date}-${meal.slot}`} household={household} meal={meal} window={window} open={selectedSlot === meal.slot} onOpen={(next) => onSelectSlot(next === false ? null : meal.slot)} onSaved={saved} openGroceries={openGroceries} />)}</div>}
    {household.demo && <p className="hint demo-date-links">Demo dates: <button className="text-button" onClick={() => onDateChange(household.demo.friday)}>Friday {household.demo.friday}</button><button className="text-button" onClick={() => onDateChange(household.demo.saturday)}>Saturday {household.demo.saturday}</button></p>}
  </section>;
}
