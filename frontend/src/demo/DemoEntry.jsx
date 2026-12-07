import { useState } from 'react';

import { api } from '../lib/api.js';
import './demo.css';

export default function DemoEntry({ onSignIn, disabled = false, onBusyChange }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function openDemo() {
    setBusy(true); onBusyChange?.(true); setError('');
    try { onSignIn(await api('/demo/start', { method: 'POST', body: {} })); }
    catch (error) { setError(error.message); }
    finally { setBusy(false); onBusyChange?.(false); }
  }
  return <section className="demo-entry" aria-label="Try Kitchen Coordinator">
    <p className="muted">Just exploring?</p>
    <button type="button" disabled={disabled || busy} onClick={openDemo}>{busy ? 'Opening demo…' : 'Try demo'}</button>
    <p className="hint">Your own four-person kitchen. Switch between Household and Cook, with saved edits kept on refresh. No account needed. Demo access lasts seven days.</p>
    {error && <p role="alert" className="error">{error}</p>}
  </section>;
}
