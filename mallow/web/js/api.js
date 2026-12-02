/* Every call the page makes to the app. POSTs carry X-Mallow: 1, which the app requires. */
const POST_HEADERS = { 'Content-Type': 'application/json', 'X-Mallow': '1' };

async function get(path) {
  const r = await fetch(path, { cache: 'no-store' });
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return r.json();
}

async function post(path, body) {
  const r = await fetch(path, { method: 'POST', headers: POST_HEADERS, body: JSON.stringify(body) });
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return r.json();
}

export const getLive = (since) => get(`/api/live?since=${encodeURIComponent(since)}`);
const qs = (o) => Object.entries(o).map(([k, v]) => `${k}=${encodeURIComponent(v ?? '')}`).join('&');
export const getHistorySummary = (f) => get(`/api/history/summary?${qs(f)}`);
export const getHistorySessions = (f) => get(`/api/history/sessions?${qs(f)}`);
export const getHistorySession = (id) => get(`/api/history/session?${qs({ id })}`);
export const getHistoryExport = (f) => get(`/api/history/export?${qs(f)}`);
export const getLimits = (range) => get(`/api/limits?${qs({ range })}`);
export const retryTrims = () => post('/api/settings', { action: 'retry-trims' });
export const getSettings = () => get('/api/settings');
export const postSettings = (body) => post('/api/settings', body);
export const ack = (id) => post('/api/ack', { id });
export const ackNotice = (id) => post('/api/notices/ack', { id });
export const sendView = (selected, foreground) => post('/api/view', { selected, foreground });
