// One report layout for every table download, so a PDF, a CSV and an Excel file of the same
// table carry the same header, columns, totals and footnote (like a shop receipt: same format every time).
//
// A report is: { slug, title, heading, date, scope, tiles: [[label, value, kind]], columns, rows, note }
//   columns: [{ label, kind: "text" | "int" | "dec" | "inr" | "small", width }]
//   rows:    [{ cells: [...raw values], muted?: bool, accent?: "#hex" (first cell colour in the PDF) }]
// Cells hold raw values (numbers stay numbers) and each format renders them its own way.
import { niceReason, sevLabel, STATUS_LABEL } from "./format.js";

export const BRAND = "stockpulse";

export const longDate = (d) =>
  new Date(`${d}T00:00:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
export const stamp = () =>
  new Date().toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
export const asOf = (date) => `Data as of the end of ${longDate(date)}, using only information known on that day.`;
export const fileName = (slug, date, ext) => `${BRAND}_${slug}_${date}.${ext}`;

// Display text for one cell, shared by the PDF (CSV and Excel keep raw numbers).
export function cellText(v, kind) {
  if (v == null || v === "") return "-";
  if (kind === "inr") return `₹${Math.round(v).toLocaleString("en-IN")}`;
  if (typeof v === "number") return v.toLocaleString("en-IN");
  return String(v);
}

/* ---------- The three reports ---------- */
const SEV_COLOR = { CRITICAL: "#dc2626", HIGH: "#ea580c", MEDIUM: "#ca8a04", LOW: "#2563eb" };

export function flagsReport({ date, rows, filters, showAll }) {
  const flagged = rows.filter((r) => r.status !== "OK");
  const count = (st) => flagged.filter((r) => r.status === st).length;
  const sum = (pred) => flagged.filter(pred).reduce((s, r) => s + r.impact_inr, 0);
  return {
    slug: showAll ? "all-pairs" : "flags",
    title: "Inventory flags",
    heading: showAll ? "All depot-SKU pairs" : "Flagged depot-SKUs",
    date,
    scope: `${rows.length} row${rows.length === 1 ? "" : "s"} · ${filters}`,
    tiles: [
      ["Stockouts", count("STOCKOUT"), "int", SEV_COLOR.CRITICAL],
      ["At risk", count("STOCKOUT_RISK"), "int", SEV_COLOR.HIGH],
      ["Overstock", count("OVERSTOCK"), "int", "#db2777"],
      ["Shortage exposure", sum((r) => r.status !== "OVERSTOCK"), "inr"],
      ["Excess capital", sum((r) => r.status === "OVERSTOCK"), "inr"],
    ],
    columns: [
      { label: "Severity", kind: "text", width: 44 }, { label: "Status", kind: "text", width: 44 },
      { label: "Depot", kind: "text", width: 56 }, { label: "Product", kind: "text", width: 104 },
      { label: "Stock", kind: "int", width: 36 }, { label: "Demand/day", kind: "dec", width: 46 },
      { label: "Cover (d)", kind: "dec", width: 38 }, { label: "In transit", kind: "int", width: 40 },
      { label: "Days to 0", kind: "text", width: 36 }, { label: "₹ impact", kind: "inr", width: 52 },
      { label: "Why", kind: "small", width: "*" },
    ],
    rows: rows.map((r) => ({
      muted: r.status === "OK",
      accent: SEV_COLOR[r.severity],
      cells: [
        r.severity ? sevLabel(r.severity) : "-", STATUS_LABEL[r.status] || r.status, r.city, r.sku_name,
        r.closing_stock, r.avg_daily_demand, r.days_of_cover, r.in_transit_units,
        r.closing_stock === 0 && r.status !== "OK" ? "Out" : r.days_to_stockout,
        r.impact_inr, (r.reasons || []).map(niceReason).join("; ") || "-",
      ],
    })),
    note: "Severity: Critical = runs out before a new order can arrive; High = runs out within lead time plus a 2-day buffer; "
      + "Medium = below safety stock, or overstock beyond the expiry limit; Low = stock above 1.5x the normal order-up-to level. ₹ impact is at unit cost.",
  };
}

export function transfersReport({ date, data }) {
  const t = data.transfers;
  return {
    slug: "transfers",
    title: "Transfer plan",
    heading: "Recommended transfers",
    date,
    scope: `${t.length} transfer${t.length === 1 ? "" : "s"} · whole cases only`,
    tiles: [
      ["Transfers", t.length, "int"],
      ["Units to move", t.reduce((s, x) => s + x.quantity, 0), "int"],
      ["Transfer cost", data.total_cost_inr, "inr"],
      ["Value protected", data.total_value_protected_inr, "inr"],
    ],
    columns: [
      { label: "Product", kind: "text", width: 90 }, { label: "From", kind: "text", width: 56 },
      { label: "To", kind: "text", width: 56 }, { label: "Receiver status", kind: "text", width: 50 },
      { label: "Quantity", kind: "int", width: 42 }, { label: "Cases", kind: "int", width: 30 },
      { label: "Lead time (d)", kind: "int", width: 38 }, { label: "Cost", kind: "inr", width: 44 },
      { label: "Value protected", kind: "inr", width: 52 }, { label: "Why", kind: "small", width: "*" },
    ],
    rows: t.map((x) => ({
      cells: [
        x.sku_name, x.from_city + (x.donor_is_overstocked ? " (overstock)" : ""), x.to_city,
        STATUS_LABEL[x.receiver_status] || x.receiver_status, x.quantity, x.cases, x.transfer_lead_time_days,
        x.total_cost_inr, x.value_protected_inr, x.why.replace(/Rs /g, "₹"),
      ],
    })),
    note: "Donors keep stock above their own order-up-to level; transfer cost is at most 25% of unit cost; cost and value are in rupees.",
  };
}

export function dataQualityReport({ date, r, titles }) {
  return {
    slug: "data-quality",
    title: "Data quality",
    heading: "Issues and how they were handled",
    date,
    scope: `${r.issues.length} issue types · covers the whole dataset (${r.date_range.map(longDate).join(" to ")})`,
    tiles: [
      ["Rows after cleaning", r.rows_after_cleaning, "int"],
      ["Issue types found", r.issues.length, "int"],
    ],
    columns: [
      { label: "Issue", kind: "text", width: 100 }, { label: "Description", kind: "small", width: 150 },
      { label: "File", kind: "small", width: 90 }, { label: "Count", kind: "int", width: 36 },
      { label: "Handling", kind: "small", width: "*" },
    ],
    rows: r.issues.map((i) => ({ cells: [titles[i.id] || i.id, i.description, i.file, i.count, i.action] })),
    note: "Counts are for the source files as delivered; the analysis uses the cleaned data.",
  };
}

/* ---------- Writers ---------- */
// The text block above the table, identical in CSV and Excel (the PDF shows the same lines in its header).
const preamble = (rep, generated) => [
  [`${BRAND} · ${rep.title}`],
  ["Report", rep.heading],
  ["Analysis date", longDate(rep.date)],
  ["Scope", rep.scope],
  ["Generated", generated],
  [],
  ...rep.tiles.map(([label, v]) => [label, v]),
  [],
];
const postamble = (rep) => [[], ["Note", rep.note], ["", asOf(rep.date)]];

function saveBlob(blob, name) {
  const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: name });
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

const csvCell = (v) => {
  if (v == null) return "";
  const s = String(v);
  return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
};

export function toCsv(rep, generated = stamp()) {
  const lines = [
    ...preamble(rep, generated),
    rep.columns.map((c) => c.label),
    ...rep.rows.map((r) => r.cells.map((v, i) => (rep.columns[i].kind === "inr" && typeof v === "number" ? Math.round(v) : v))),
    ...postamble(rep),
  ];
  return "﻿" + lines.map((l) => l.map(csvCell).join(",")).join("\r\n") + "\r\n"; // BOM so Excel reads ₹ correctly
}

export async function downloadReport(rep, format) {
  const generated = stamp();
  const name = fileName(rep.slug, rep.date, format);
  if (format === "csv") return saveBlob(new Blob([toCsv(rep, generated)], { type: "text/csv;charset=utf-8" }), name);
  if (format === "xlsx") {
    const { toXlsx } = await import("./xlsx.js");
    return saveBlob(new Blob([toXlsx(rep, { preamble: preamble(rep, generated), postamble: postamble(rep) })],
      { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" }), name);
  }
  const { pdfMake, reportDoc } = await import("./pdf.js");
  return (await pdfMake()).createPdf(reportDoc(rep, generated)).download(name);
}
