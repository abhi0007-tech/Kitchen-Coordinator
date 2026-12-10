import { useEffect, useState } from 'react';

import { api } from '../lib/api.js';

// Read the same saved meals and grocery calculations as the working screens.
// This hook neither seeds data nor applies any walkthrough changes.
export function useDemoProgress(household, screen) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    if (!household.demo) return;
    const refresh = (event) => {
      if (!event.detail || event.detail.householdId === household.id) setRevision((n) => n + 1);
    };
    window.addEventListener('kitchen-data-saved', refresh);
    window.addEventListener('focus', refresh);
    return () => { window.removeEventListener('kitchen-data-saved', refresh); window.removeEventListener('focus', refresh); };
  }, [household.id, !!household.demo]);
  useEffect(() => {
    if (!household.demo) return;
    const controller = new AbortController(); setLoading(true); setError('');
    const { friday, saturday } = household.demo;
    const base = `/households/${household.id}`;
    Promise.all([
      api(`${base}/meals/${saturday}/dinner`, { signal: controller.signal }),
      api(`${base}/groceries?start=${friday}&end=${saturday}`, { signal: controller.signal }),
    ]).then(([meal, groceries]) => { if (!controller.signal.aborted) setData({ meal, rice: groceries.items.find((item) => item.ingredient_key === 'uncooked rice' && item.unit === 'g') }); })
      .catch((error) => { if (error.name !== 'AbortError') { setData(null); setError(error.message); } })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [household.id, household.role, household.demo?.friday, household.demo?.saturday, screen, revision]);
  return { ...data, loading, error, refresh: () => setRevision((n) => n + 1) };
}
