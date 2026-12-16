// Locally, Vite proxies /api to port 8000, so the base is empty. A deployed build sets VITE_API_BASE
// to the API's address (e.g. https://inventory-agent-api.onrender.com); a trailing slash is ignored.
const BASE = (import.meta.env.VITE_API_BASE || "").replace(/\/+$/, "");

async function get(path, params = {}) {
  const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== "" && v != null));
  const res = await fetch(`${BASE}/api/${path}${qs.toString() ? `?${qs}` : ""}`);
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `${res.status} ${res.statusText}`);
  }
  return res.json();
}

export const api = {
  meta: () => get("meta"),
  flags: (date) => get("flags", { date }),
  pairs: (date) => get("pairs", { date }),
  summary: (date, refresh = false) => get("summary", { date, refresh }),
  transfers: (date) => get("transfers", { date }),
  pair: (date, depot_id, sku_id) => get("pair", { date, depot_id, sku_id }),
  dq: () => get("dq-report"),
};
