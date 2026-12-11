import { useState } from 'react';

import { api } from '../../lib/api.js';
import DemoEntry from '../../demo/DemoEntry.jsx';

export default function SignIn({ onSignIn }) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [demoBusy, setDemoBusy] = useState(false);
  const [error, setError] = useState('');
  async function submit(event) {
    event.preventDefault(); setBusy(true); setError('');
    try { onSignIn(await api('/auth/login', { method: 'POST', body: { email, password } })); }
    catch (error) { setError(error.message); }
    finally { setBusy(false); }
  }
  return <><div className="welcome-layout"><section className="welcome-story" aria-labelledby="welcome-title">
    <p className="eyebrow">One kitchen. Everyone in sync.</p><h1 id="welcome-title">From “who’s home?”<br />to “dinner’s ready.”</h1>
    <p className="welcome-description">A shared space for your household and cook to plan meals, prepare the right portions, and shop for what is missing.</p>
    <ol className="welcome-steps"><li><span aria-hidden="true">1</span><div><strong>Plan together</strong><p>Ask for meal ideas and choose what you would like to eat.</p></div></li><li><span aria-hidden="true">2</span><div><strong>Prepare with confidence</strong><p>Your cook receives confirmed meals, people, and serving times.</p></div></li><li><span aria-hidden="true">3</span><div><strong>Buy only what you need</strong><p>Grocery quantities follow the plan automatically.</p></div></li></ol>
  </section><section className="sign-in panel" aria-labelledby="sign-in-title">
    <p className="eyebrow">Your kitchen is waiting</p><h2 id="sign-in-title">Welcome back</h2>
    <p className="muted">Sign in as a household member or an assigned cook.</p>
    <form onSubmit={submit}>
      <label>Email<input type="email" autoComplete="username" required maxLength={254} value={email} onChange={(e) => setEmail(e.target.value)} /></label>
      <label>Password<input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></label>
      {error && <p role="alert" className="error">{error}</p>}<button className="primary" disabled={busy || demoBusy}>{busy ? 'Signing in…' : 'Sign in'}</button>
    </form>
  </section></div>
    <DemoEntry onSignIn={onSignIn} disabled={busy} onBusyChange={setDemoBusy} />
  </>;
}
