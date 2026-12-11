import { useEffect, useState } from 'react';
import { api } from '../../lib/api.js';

export default function useDishRequests(household) {
  const [result, setResult] = useState(null), [error, setError] = useState('');
  const [refresh, setRefresh] = useState(0);
  const id = household?.id, role = household?.role, start = household?.demo?.friday;
  useEffect(() => {
    setResult(null); setError('');
    if (!id || role !== 'cook') return;
    const controller = new AbortController();
    let active = true, running = false;
    async function load() {
      if (running) return;
      running = true;
      try {
        const data = await api(`/households/${id}/dish-requests${start ? `?start=${start}` : ''}`, { signal: controller.signal });
        if (active) { setResult({ id, data }); setError(''); }
      } catch (e) { if (active && e.name !== 'AbortError') setError(e.message); }
      finally { running = false; }
    }
    const changed = (event) => { if (event.detail.householdId === id) load(); };
    const visible = () => { if (document.visibilityState !== 'hidden') load(); };
    load(); const timer = setInterval(visible, 20000);
    window.addEventListener('focus', load); window.addEventListener('kitchen-data-saved', changed); document.addEventListener('visibilitychange', visible);
    return () => { active = false; controller.abort(); clearInterval(timer); window.removeEventListener('focus', load); window.removeEventListener('kitchen-data-saved', changed); document.removeEventListener('visibilitychange', visible); };
  }, [id, role, start, refresh]);
  return { data: result?.id === id && role === 'cook' ? result.data : null, error, refresh: () => setRefresh((n) => n + 1) };
}
