const TIMEOUT_MS = 15000;

/** fetch + JSON with a time limit. Rejects with AbortError when `signal` cancels it, or TimeoutError when it takes too long. */
async function request(path, { signal, ...options } = {}) {
  const limit = AbortSignal.timeout(TIMEOUT_MS);
  const res = await fetch(path, { ...options, signal: signal ? AbortSignal.any([signal, limit]) : limit });
  let body = null;
  try { body = await res.json(); } catch (err) {
    if (res.ok) throw err;   // cut off, timed out or not JSON: never pass an empty answer on as a result
  }
  if (!res.ok) {
    const err = new Error(`Request to ${path} failed (${res.status})`);
    err.status = res.status;
    err.body = body;
    throw err;
  }
  return body;
}

export const api = {
  health: () => request('/health'),
  performance: () => request('/performance'),
  examples: () => request('/example-patients'),
  globalImportance: () => request('/global-importance'),
  operatingCurves: () => request('/operating-curves'),
  predict: (payload, signal) => request('/predict', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal,
  }),
};
