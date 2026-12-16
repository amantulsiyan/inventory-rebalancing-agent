// Locally, Vite proxies /api to port 8000, so the base is empty. A deployed build sets VITE_API_BASE
// to the API's address (e.g. https://inventory-agent-api.onrender.com); a trailing slash is ignored.
const BASE = (import.meta.env.VITE_API_BASE || "").replace(/\/+$/, "");

// The free Render API sleeps when idle and can answer 502/503/504 (or drop the connection) while it
// wakes or redeploys. Retry those for about a minute before giving up; real errors (4xx) fail at once.
const RETRY_STATUS = new Set([502, 503, 504]);
const DELAYS_MS = [2000, 4000, 8000, 15000, 30000];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function get(path, params = {}) {
  const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== "" && v != null));
  const url = `${BASE}/api/${path}${qs.toString() ? `?${qs}` : ""}`;
  for (let attempt = 0; ; attempt++) {
    let res;
    try {
      res = await fetch(url);
    } catch (e) {
      if (attempt < DELAYS_MS.length) { await sleep(DELAYS_MS[attempt]); continue; }
      throw new Error("Can't reach the server. It may be starting up; try again in a minute.");
    }
    if (RETRY_STATUS.has(res.status) && attempt < DELAYS_MS.length) { await sleep(DELAYS_MS[attempt]); continue; }
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      if (RETRY_STATUS.has(res.status)) throw new Error("The server is still starting up. Try again in a minute.");
      throw new Error(typeof body.detail === "string" ? body.detail : `${res.status} ${res.statusText}`);
    }
    return res.json();
  }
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
