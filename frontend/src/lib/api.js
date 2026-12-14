
import { apiUrl } from './apiBase.js';

export class ApiError extends Error {
  constructor(message, status, detail) { super(message); this.status = status; this.detail = detail; }
}

export async function api(path, { body, ...options } = {}) {
  let response;
  try {
    response = await fetch(apiUrl(path), {
      ...options, credentials: 'same-origin', cache: 'no-store',
      headers: { 'Content-Type': 'application/json', ...options.headers },
      ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
    });
  } catch (error) {
    if (error.name === 'AbortError') throw error;
    throw new ApiError('Connection unavailable. Please try again.', 0);
  }
  const data = response.status === 204 ? null : await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401 && !path.startsWith('/auth/')) window.dispatchEvent(new Event('session-expired'));
    const householdMatch = path.match(/^\/households\/(\d+)(?:\/|$)/);
    if (response.status === 404 && response.headers.get('X-Household-Access') === 'unavailable' && householdMatch) {
      window.dispatchEvent(new CustomEvent('household-access-lost', { detail: { householdId: Number(householdMatch[1]) } }));
    }
    const detail = Array.isArray(data.detail) ? data.detail.map((item) => item.msg).join(' ') : data.detail;
    throw new ApiError(typeof detail === 'object' ? detail.message || 'Refresh to review the current version.' : detail || 'Unable to save this change. Please try again.', response.status, detail);
  }
  const changedHousehold = path.match(/^\/households\/(\d+)(?:\/|$)/);
  const method = (options.method || 'GET').toUpperCase();
  if (changedHousehold && !['GET', 'HEAD'].includes(method) && !path.endsWith('/ideas') &&
      (!path.includes('/assistant/') && !path.includes('/weekly-plan/drafts') || path.endsWith('/confirm'))) {
    window.dispatchEvent(new CustomEvent('kitchen-data-saved', { detail: { householdId: Number(changedHousehold[1]) } }));
  }
  return data;
}
