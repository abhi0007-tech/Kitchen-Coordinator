import { useEffect, useState } from 'react';
import { api } from './api.js';

// Shared read/refresh behavior. All kitchen quantities remain server calculations.
export default function useKitchenData(householdId, path) {
  const [data, setData] = useState(null), [error, setError] = useState(''), [revision, setRevision] = useState(0);
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController(); let active = true, sequence = 0;
    setData(null); setError('');
    async function load() {
      const current = ++sequence;
      try { const value = await api(`/households/${householdId}${path}`, { signal: controller.signal }); if (active && current === sequence) { setData(value); setError(''); } }
      catch (e) { if (active && current === sequence && e.name !== 'AbortError') setError(e.message); }
    }
    const changed = (e) => { if (e.detail.householdId === householdId) load(); };
    load(); const timer = setInterval(() => { if (!document.hidden) load(); }, 20000);
    window.addEventListener('focus', load); window.addEventListener('kitchen-data-saved', changed);
    return () => { active = false; controller.abort(); clearInterval(timer); window.removeEventListener('focus', load); window.removeEventListener('kitchen-data-saved', changed); };
  }, [householdId, path, revision]);
  return { data, error, refresh: () => setRevision((n) => n + 1) };
}
