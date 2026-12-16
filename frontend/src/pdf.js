// PDF export for the flags table and the AI summary (built in the browser with pdfmake).
// pdfmake is loaded only when someone clicks Download, so it doesn't weigh down the page.
import { niceReason, STATUS_LABEL, sevLabel } from "./format.js";

const INK = "#111214", MUTED = "#6b6e76", LINE = "#e4e4e7", BRAND = "#f97316";
const SEV_COLOR = { CRITICAL: "#dc2626", HIGH: "#ea580c", MEDIUM: "#ca8a04", LOW: "#2563eb" };

let loaded;
export async function pdfMake() {
  loaded ??= Promise.all([import("pdfmake/build/pdfmake"), import("pdfmake/build/vfs_fonts")]).then(([pm, fonts]) => {
    const m = pm.default || pm;
    m.addVirtualFileSystem(fonts.default || fonts);
    return m;
  });
  return loaded;
}

// The analysis date is a calendar day, so format it in UTC to avoid shifting it a day.
const longDate = (d) => new Date(`${d}T00:00:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
const stamp = () => new Date().toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
const rupees = (v) => `₹${Math.round(v || 0).toLocaleString("en-IN")}`;
const n = (v) => (v == null ? "-" : typeof v === "number" ? v.toLocaleString("en-IN") : String(v));

function header(title, date, landscape) {
  return {
    margin: [40, 24, 40, 0],
    stack: [
      {
        columns: [
          { width: "auto", stack: [{ canvas: [ // the app's mark: dark tile, three bars, marker over the tallest
            { type: "rect", x: 0, y: 1, w: 16, h: 16, r: 5, color: INK },
            { type: "rect", x: 4, y: 9, w: 2, h: 4, r: 1, color: "#8a8b8d" },
            { type: "rect", x: 7, y: 6.5, w: 2, h: 6.5, r: 1, color: "#ffffff" },
            { type: "rect", x: 10, y: 10, w: 2, h: 3, r: 1, color: "#8a8b8d" },
            { type: "rect", x: 6.2, y: 4, w: 3.6, h: 1.2, r: 0.6, color: BRAND }] }] },
          { width: "*", margin: [8, 0, 0, 0], text: [{ text: "stock", bold: true, fontSize: 12 }, { text: "pulse", fontSize: 12, color: "#55585f" }, { text: `   ${title}`, color: MUTED, fontSize: 10 }] },
          { width: "auto", alignment: "right", fontSize: 9, color: MUTED, text: [`Analysis date: `, { text: longDate(date), color: INK, bold: true }] },
        ],
      },
      { canvas: [{ type: "line", x1: 0, y1: 8, x2: landscape ? 762 : 515, y2: 8, lineWidth: 0.6, lineColor: LINE }] },
    ],
  };
}

const footer = (date, generated) => (page, pages) => ({
  margin: [40, 10, 40, 0],
  columns: [
    { text: `Data as of the end of ${longDate(date)}, using only information known on that day. Generated ${generated}.`, fontSize: 7.5, color: MUTED },
    { text: `Page ${page} of ${pages}`, alignment: "right", fontSize: 7.5, color: MUTED, width: "auto" },
  ],
});

const base = (date, title, landscape) => {
  const generated = stamp();
  return {
    pageSize: "A4",
    pageOrientation: landscape ? "landscape" : "portrait",
    pageMargins: [40, 64, 40, 40],
    header: header(title, date, landscape),
    footer: footer(date, generated),
    defaultStyle: { font: "Roboto", fontSize: 9, color: INK, lineHeight: 1.2 },
    info: { title: `${title} - ${date}`, author: "stockpulse", subject: "Inventory rebalancing" },
  };
};

function save(m, doc, filename) {
  return m.createPdf(doc).download(filename);
}

/* ---------- Flags table ---------- */
export async function downloadFlagsPdf(args) {
  return save(await pdfMake(), flagsDoc(args), `inventory-flags_${args.date}.pdf`);
}

export function flagsDoc({ date, rows, filters, showAll }) {
  const flagged = rows.filter((r) => r.status !== "OK");
  const count = (st) => flagged.filter((r) => r.status === st).length;
  const shortage = flagged.filter((r) => r.status !== "OVERSTOCK").reduce((s, r) => s + r.impact_inr, 0);
  const excess = flagged.filter((r) => r.status === "OVERSTOCK").reduce((s, r) => s + r.impact_inr, 0);

  const tile = (label, value, color = INK) => ({
    stack: [{ text: label, fontSize: 8, color: MUTED }, { text: value, fontSize: 15, bold: true, color, margin: [0, 2, 0, 0] }],
    margin: [10, 8, 10, 8],
  });
  const strip = {
    table: { widths: ["*", "*", "*", "*", "*"], body: [[
      tile("Stockouts", String(count("STOCKOUT")), SEV_COLOR.CRITICAL),
      tile("At risk", String(count("STOCKOUT_RISK")), SEV_COLOR.HIGH),
      tile("Overstock", String(count("OVERSTOCK")), "#db2777"),
      tile("Shortage exposure", rupees(shortage)),
      tile("Excess capital", rupees(excess)),
    ]] },
    layout: { hLineColor: LINE, vLineColor: LINE, hLineWidth: () => 0.6, vLineWidth: () => 0.6, fillColor: () => "#fafafa" },
    margin: [0, 0, 0, 12],
  };

  const head = ["Severity", "Status", "Depot", "Product", "Stock", "Demand/day", "Cover (d)", "In transit", "Days to 0", "₹ impact", "Why"]
    .map((t, i) => ({ text: t, bold: true, color: MUTED, fontSize: 8, alignment: i >= 4 && i <= 9 ? "right" : "left" }));
  const body = rows.map((r) => [
    { text: r.severity ? sevLabel(r.severity) : "-", bold: !!r.severity, color: SEV_COLOR[r.severity] || MUTED },
    STATUS_LABEL[r.status] || r.status,
    r.city,
    r.sku_name,
    { text: n(r.closing_stock), alignment: "right" },
    { text: n(r.avg_daily_demand), alignment: "right" },
    { text: n(r.days_of_cover), alignment: "right" },
    { text: n(r.in_transit_units), alignment: "right" },
    { text: r.closing_stock === 0 && r.status !== "OK" ? "Out" : n(r.days_to_stockout), alignment: "right" },
    { text: rupees(r.impact_inr), alignment: "right" },
    { text: (r.reasons || []).map(niceReason).join("; ") || "-", fontSize: 7.5, color: MUTED },
  ].map((c) => (typeof c === "string" ? { text: c } : c)).map((c) => (r.status === "OK" ? { ...c, color: MUTED } : c)));

  return {
    ...base(date, "Inventory flags", true),
    content: [
      { text: showAll ? "All depot-SKU pairs" : "Flagged depot-SKUs", fontSize: 18, bold: true },
      { text: `${rows.length} row${rows.length === 1 ? "" : "s"} · ${filters}`, color: MUTED, margin: [0, 2, 0, 12] },
      strip,
      rows.length ? {
        table: { headerRows: 1, dontBreakRows: true, widths: [44, 44, 56, 104, 36, 46, 38, 40, 36, 52, "*"], body: [head, ...body] },
        layout: {
          hLineWidth: (i, node) => (i === 1 ? 0.8 : i === 0 || i === node.table.body.length ? 0 : 0.4),
          vLineWidth: () => 0, hLineColor: (i) => (i === 1 ? "#c4c4c8" : LINE),
          paddingTop: () => 4, paddingBottom: () => 4, paddingLeft: () => 4, paddingRight: () => 4,
          fillColor: (i) => (i > 0 && i % 2 === 0 ? "#fafafa" : null),
        },
      } : { text: "No rows match the current filters.", color: MUTED },
      { text: "Severity: Critical = runs out before a new order can arrive; High = runs out within lead time plus a 2-day buffer; Medium = below safety stock, or overstock beyond the expiry limit; Low = stock above 1.5x the normal order-up-to level. ₹ impact is at unit cost.",
        fontSize: 7.5, color: MUTED, margin: [0, 10, 0, 0] },
    ],
  };
}

/* ---------- AI summary (markdown to pdfmake) ---------- */
// Inline: **bold**; drop other markdown marks (*, _, `) that would show as literal characters.
function inline(text) {
  const out = [];
  text.split(/(\*\*[^*]+\*\*)/g).filter(Boolean).forEach((part) => {
    const bold = part.startsWith("**") && part.endsWith("**");
    const t = (bold ? part.slice(2, -2) : part).replace(/(^|\s)[*_]([^*_]+)[*_](?=\s|[.,;:]|$)/g, "$1$2").replace(/`/g, "");
    out.push(bold ? { text: t, bold: true } : t);
  });
  return out;
}

export function markdownToPdf(md) {
  const blocks = [];
  let list = null; // { type: "ul" | "ol", indent, items }
  const flush = () => {
    if (!list) return;
    blocks.push(list.type === "ul"
      ? { ul: list.items, margin: [list.indent * 14, 0, 0, 6] }
      : { ol: list.items, start: list.start, margin: [list.indent * 14, 0, 0, 6] });
    list = null;
  };
  for (const raw of md.replace(/\r/g, "").split("\n")) {
    const line = raw.replace(/\s+$/, "");
    if (!line.trim()) { flush(); continue; }
    const indent = Math.min(2, Math.floor((line.match(/^\s*/)[0].length) / 2));
    const h = line.match(/^\s*(#{1,6})\s+(.*)$/);
    const ul = line.match(/^\s*[-*+]\s+(.*)$/);
    const ol = line.match(/^\s*(\d+)[.)]\s+(.*)$/);
    if (h) {
      flush();
      blocks.push({ text: inline(h[2]), bold: true, fontSize: h[1].length <= 2 ? 14 : 12, margin: [0, 8, 0, 4] });
    } else if (ul || ol) {
      const type = ul ? "ul" : "ol";
      if (!list || list.type !== type || list.indent !== indent) {
        flush();
        list = { type, indent, items: [], start: ol ? Number(ol[1]) : 1 };
      }
      list.items.push({ text: inline(ul ? ul[1] : ol[2]), margin: [0, 0, 0, 3] });
    } else {
      flush();
      blocks.push({ text: inline(line.trim()), margin: [0, 0, 0, 6] });
    }
  }
  flush();
  return blocks;
}

export async function downloadSummaryPdf(args) {
  return save(await pdfMake(), summaryDoc(args), `ai-summary_${args.date}.pdf`);
}

export function summaryDoc({ date, summary }) {
  const s = summary;
  const verified = s.source === "gemini" && !s.unverified_numbers?.length && !s.leaked_fields?.length;
  const check = s.source !== "gemini" ? "Template summary built by the engine (Gemini was unavailable)."
    : verified ? "Number check passed: every number appears in the engine's data."
      : [s.unverified_numbers?.length ? `Numbers not found in the data: ${s.unverified_numbers.join(", ")}.` : "",
        s.leaked_fields?.length ? `Contains internal field names: ${s.leaked_fields.join(", ")}.` : ""].join(" ");
  return {
    ...base(date, "AI summary", false),
    defaultStyle: { font: "Roboto", fontSize: 10.5, color: INK, lineHeight: 1.3 },
    content: [
      { text: "Daily planner summary", fontSize: 18, bold: true },
      { text: longDate(date), color: MUTED, margin: [0, 2, 0, 14] },
      ...markdownToPdf(s.summary || ""),
      {
        margin: [0, 16, 0, 0],
        table: { widths: ["*"], body: [[{
          margin: [10, 8, 10, 8], fontSize: 8.5, color: MUTED,
          stack: [
            { text: [{ text: "Source: ", bold: true, color: INK }, s.source === "gemini" ? `Google Gemini (${s.model})` : "Template (no LLM)",
              s.tool_calls?.length ? ` · ${s.tool_calls.length} data lookup${s.tool_calls.length > 1 ? "s" : ""} by the agent` : ""] },
            { text: [{ text: "Check: ", bold: true, color: INK }, { text: check, color: verified || s.source !== "gemini" ? MUTED : SEV_COLOR.HIGH }], margin: [0, 3, 0, 0] },
            { text: "All figures are computed by the engine; the language model only writes them up.", margin: [0, 3, 0, 0] },
          ],
        }]] },
        layout: { hLineColor: LINE, vLineColor: LINE, hLineWidth: () => 0.6, vLineWidth: () => 0.6, fillColor: () => "#fafafa" },
      },
    ],
  };
}
