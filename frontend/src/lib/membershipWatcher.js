import { api } from './api.js';

export function watchMemberships({ userId, onUpdate, onExpired, onRevoked, apiCall = api, browser = window, intervalMs = 15000 }) {
  let stopped = false;
  let revision = 0;
  async function refresh() {
    if (stopped || browser.document.visibilityState === 'hidden') return;
    const current = ++revision;
    try {
      const user = await apiCall('/auth/me');
      if (stopped || current !== revision) return;
      if (user.id !== userId) { onExpired(); return; }
      onUpdate(user);
    } catch (error) {
      if (!stopped && current === revision && error.status === 401) onExpired();
      // A network/503 failure is not proof that an assignment was removed.
    }
  }
  function revoked(event) {
    const id = event.detail?.householdId;
    if (!Number.isSafeInteger(id) || id <= 0) return;
    ++revision; // Do not let an older in-flight response restore the old list.
    onRevoked(id);
    void refresh();
  }
  browser.addEventListener('focus', refresh);
  browser.document.addEventListener('visibilitychange', refresh);
  browser.addEventListener('household-access-lost', revoked);
  const timer = browser.setInterval(refresh, intervalMs);
  return {
    refresh,
    stop() {
      stopped = true; ++revision;
      browser.clearInterval(timer);
      browser.removeEventListener('focus', refresh);
      browser.document.removeEventListener('visibilitychange', refresh);
      browser.removeEventListener('household-access-lost', revoked);
    },
  };
}
