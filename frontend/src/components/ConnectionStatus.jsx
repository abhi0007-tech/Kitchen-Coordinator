import { useEffect, useState } from 'react';


const messages = { checking: 'Checking connection', connected: 'Database connected', unavailable: 'Connection unavailable' };

export default function ConnectionStatus() {
  const [status, setStatus] = useState('checking');
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    const timeout = setTimeout(() => controller.abort(), 10000);
    setStatus('checking');
    async function checkConnection() {
      try {
        const response = await fetch('/api/health', { signal: controller.signal, cache: 'no-store' });
        if (!response.ok) throw new Error();
        const health = await response.json();
        if (health.status !== 'ok' || health.database !== 'connected') throw new Error();
        if (active) setStatus('connected');
      } catch { if (active) setStatus('unavailable'); }
      finally { clearTimeout(timeout); }
    }
    checkConnection();
    return () => { active = false; clearTimeout(timeout); controller.abort(); };
  }, [attempt]);
  return <div className={`connection-inline ${status}`}><span role="status"><span className="status-indicator" aria-hidden="true" />{messages[status]}</span>{status === 'unavailable' && <button className="text-button" onClick={() => setAttempt((value) => value + 1)}>Retry</button>}</div>;
}
