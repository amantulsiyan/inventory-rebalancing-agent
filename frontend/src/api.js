async function get(path, params = {}) {
  const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== "" && v != null));
  const res = await fetch(`/api/${path}${qs.toString() ? `?${qs}` : ""}`);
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
