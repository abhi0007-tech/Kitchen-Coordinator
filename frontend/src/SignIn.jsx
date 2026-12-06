import { useState } from 'react';
import { api } from './api.js';

export default function SignIn({ onSignIn }) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function submit(event) {
    event.preventDefault(); setBusy(true); setError('');
    try { onSignIn(await api('/auth/login', { method: 'POST', body: { email, password } })); }
    catch (error) { setError(error.message); }
    finally { setBusy(false); }
  }
  async function tryDemo() {
    setBusy(true); setError('');
    try { onSignIn(await api('/demo/start', { method: 'POST', body: {} })); }
    catch (error) { setError(error.message); }
    finally { setBusy(false); }
  }
  return <section className="sign-in panel">
    <p className="eyebrow">Welcome to your kitchen</p><h1>A little planning.<br />A calmer kitchen.</h1>
    <p className="muted">Sign in to coordinate meals, people, and food preferences.</p>
    <div className="demo-entry"><button className="primary" type="button" disabled={busy} onClick={tryDemo}>{busy ? 'Opening kitchen…' : 'Try demo'}</button><p className="hint">Your own four-person kitchen. Switch between Household and Cook, with saved edits kept on refresh. No account needed. Demo access lasts seven days.</p></div>
    <form onSubmit={submit}>
      <label>Email<input type="email" autoComplete="username" required maxLength={254} value={email} onChange={(e) => setEmail(e.target.value)} /></label>
      <label>Password<input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></label>
      {error && <p role="alert" className="error">{error}</p>}<button className="primary" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
    </form>
  </section>;
}
