export const inr = (v) => `₹${Math.round(v || 0).toLocaleString("en-IN")}`;

// Compact Indian format: ₹1.22L, ₹45.3K
export const inrShort = (v) => {
  const n = Math.round(v || 0);
  if (n >= 1e7) return `₹${(n / 1e7).toFixed(2)}Cr`;
  if (n >= 1e5) return `₹${(n / 1e5).toFixed(2)}L`;
  if (n >= 1e3) return `₹${(n / 1e3).toFixed(1)}K`;
  return `₹${n}`;
};

export const num = (v) => (v == null ? "—" : typeof v === "number" ? v.toLocaleString("en-IN") : v);

export const STATUS_LABEL = { STOCKOUT: "Stockout", STOCKOUT_RISK: "At risk", OVERSTOCK: "Overstock", OK: "Healthy" };
export const SEV_RANK = { CRITICAL: 0, HIGH: 1, MEDIUM: 2, LOW: 3 };
// Within a severity, shortages come before overstock
export const STATUS_RANK = { STOCKOUT: 0, STOCKOUT_RISK: 1, OVERSTOCK: 2 };

// Severity as a label; healthy pairs (shown with "Show all pairs") have none
export const sevLabel = (sev) => (sev ? sev[0] + sev.slice(1).toLowerCase() : "OK");
// Sort key: severity, then shortages before overstock, then ₹ impact. Healthy pairs go last.
export const flagRank = (x) =>
  (SEV_RANK[x.severity] ?? 4) * 1e12 + (STATUS_RANK[x.status] ?? 3) * 1e10 - (x.impact_inr || 0);

// Engine reasons are plain lower-case notes ("closing stock is 0", "... (1068 units)"):
// capitalise them and group 4+ digit numbers for display.
export const niceReason = (r) => {
  const s = r.replace(/\b\d{4,}\b/g, (d) => Number(d).toLocaleString("en-IN"));
  return s[0].toUpperCase() + s.slice(1);
};

export const days = (n) => `${n} day${n === 1 ? "" : "s"}`;
// "2026-11-08" -> "8 Nov 2026"
export const niceDate = (iso) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
