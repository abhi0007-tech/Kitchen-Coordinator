import { useId, useState } from 'react';

import { api } from '../lib/api.js';
import './demo.css';

export default function DemoEntry({ onSignIn, disabled = false, onBusyChange }) {
  const descriptionId = useId();
  const submission = new URLSearchParams(window.location.search).get('demo') === 'submission';
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function openDemo() {
    setBusy(true); onBusyChange?.(true); setError('');
    try { onSignIn(await api(`/demo/start${submission ? '?scenario=submission' : ''}`, { method: 'POST', body: {} })); }
    catch (error) { setError(error.message); }
    finally { setBusy(false); onBusyChange?.(false); }
  }
  return <aside className="demo-entry" aria-label="Try Kitchen Coordinator">
    {error && <p role="alert" className="error">{error}</p>}
    <span className="demo-entry-caption">Explore a sample kitchen</span><button className="demo-entry-button" type="button" aria-describedby={descriptionId} disabled={disabled || busy} onClick={openDemo}>{busy ? 'Opening demo…' : 'Try demo'}</button>
    <p id={descriptionId} className="demo-entry-description">Your own {submission ? 'three' : 'four'}-person kitchen. Switch between Household and Cook, with saved edits kept on refresh. No account needed. Demo access lasts seven days.</p>
  </aside>;
}
