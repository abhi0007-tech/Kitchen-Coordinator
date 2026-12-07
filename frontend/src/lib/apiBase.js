// Public configuration only. This app uses same-origin session cookies.
export function apiUrl(path, base = import.meta.env?.VITE_API_BASE_URL || '/api', origin = window.location.origin) {
  let url;
  try { url = new URL(base, origin); }
  catch { throw new Error('VITE_API_BASE_URL must be a valid same-origin API URL.'); }
  if (!['http:', 'https:'].includes(url.protocol) || url.origin !== origin || url.username || url.password || url.search || url.hash) {
    throw new Error('VITE_API_BASE_URL must be a same-origin API URL without credentials, query, or fragment.');
  }
  return `${url.pathname.replace(/\/$/, '')}${path}`;
}
