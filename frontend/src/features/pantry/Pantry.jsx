import { useEffect, useState } from 'react';
import { api } from '../../lib/api.js';
import { estimateTime } from '../../lib/dates.js';
import Disclosure from '../../components/Disclosure.jsx';
import PantryCheck from './PantryCheck.jsx';

export default function Pantry({ household, openGroceries }) {
  const [rows, setRows] = useState(null), [error, setError] = useState(''), [notice, setNotice] = useState('');
  const [refresh, setRefresh] = useState(0), [query, setQuery] = useState('');
  useEffect(() => {
    const controller = new AbortController(); setRows(null); setError('');
    api(`/households/${household.id}/pantry`, { signal: controller.signal }).then(setRows).catch((e) => { if (e.name !== 'AbortError') setError(e.message); });
    return () => controller.abort();
  }, [household.id, refresh]);
  function saved(message) { setNotice(message); setRefresh((n) => n + 1); }
  const matches = rows?.filter((row) => row.ingredient_key.includes(query.toLowerCase()));
  return <section aria-labelledby="pantry-title"><div className="section-heading"><div><p className="eyebrow">What’s on hand</p><h2 id="pantry-title">Pantry</h2><p className="muted">Measured household balances. Incoming deliveries stay separate.</p></div><button onClick={() => openGroceries()}>See grocery needs</button></div>
    {notice && <p role="status" className="success">{notice}</p>}{error && <p role="alert" className="error">{error} <button onClick={() => setRefresh((n) => n + 1)}>Retry pantry</button></p>}
    {!rows && !error && <p role="status">Loading pantry balances…</p>}
    {rows && <><label className="dish-search">Find an ingredient<input type="search" placeholder="Search rice, dal…" value={query} onChange={(e) => setQuery(e.target.value)} /></label>{!rows.length ? <p className="panel">No pantry checks yet. Open a planned meal’s ingredient check or the grocery list to record what is on hand.</p> : !matches.length ? <p>No ingredients match your search.</p> : <div className="pantry-grid">{matches.map((row) => <article className="panel pantry-card" key={`${row.id}-${row.version}`}><h3>{row.ingredient_key}</h3><p className="pantry-balance">{row.state === 'confirmed' ? `${row.quantity} ${row.unit}` : 'Needs checking'}</p><p className="hint">{row.state === 'confirmed' && Number(row.quantity) === 0 ? 'Checked and empty · ' : ''}Last check: {row.checked_at ? estimateTime(row.checked_at, household.timezone) : 'Not checked'}</p>{household.role === 'cook' && <Disclosure title="Update balance"><PantryCheck householdId={household.id} item={{ ingredient_key: row.ingredient_key, ingredient: row.ingredient_key, unit: row.unit, pantry: row, pantry_version: row.version }} onSaved={saved} /></Disclosure>}</article>)}</div>}</>}
  </section>;
}
