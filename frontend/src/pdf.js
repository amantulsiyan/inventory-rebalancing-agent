// PDF export for the table reports (layout shared with CSV and Excel, see report.js) and the AI summary (built in the browser with pdfmake).
// pdfmake is loaded only when someone clicks Download, so it doesn't weigh down the page.
import { asOf, BRAND as APP, cellText, fileName, longDate, stamp } from "./report.js";

const INK = "#111214", MUTED = "#6b6e76", LINE = "#e4e4e7", BRAND = "#f97316";
const WARN = "#ea580c";

let loaded;
export async function pdfMake() {
  loaded ??= Promise.all([import("pdfmake/build/pdfmake"), import("pdfmake/build/vfs_fonts")]).then(([pm, fonts]) => {
    const m = pm.default || pm;
    m.addVirtualFileSystem(fonts.default || fonts);
    return m;
  });
  return loaded;
}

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
    { text: `${asOf(date)} Generated ${generated}.`, fontSize: 7.5, color: MUTED },
    { text: `Page ${page} of ${pages}`, alignment: "right", fontSize: 7.5, color: MUTED, width: "auto" },
  ],
});

const base = (date, title, landscape, generated = stamp()) => {
  return {
    pageSize: "A4",
    pageOrientation: landscape ? "landscape" : "portrait",
    pageMargins: [40, 64, 40, 40],
    header: header(title, date, landscape),
    footer: footer(date, generated),
    defaultStyle: { font: "Roboto", fontSize: 9, color: INK, lineHeight: 1.2 },
    info: { title: `${title} - ${date}`, author: APP, subject: "Inventory rebalancing" },
  };
};

/* ---------- Any table report (see report.js): same layout as the CSV and Excel files ---------- */
export function reportDoc(rep, generated = stamp()) {
  const wide = rep.columns.length > 6;
  const tile = ([label, value, kind, color]) => ({
    stack: [{ text: label, fontSize: 8, color: MUTED }, { text: cellText(value, kind), fontSize: 15, bold: true, color: color || INK, margin: [0, 2, 0, 0] }],
    margin: [10, 8, 10, 8],
  });
  const right = (c) => c.kind === "int" || c.kind === "dec" || c.kind === "inr";
  const head = rep.columns.map((c) => ({ text: c.label, bold: true, color: MUTED, fontSize: 8, alignment: right(c) ? "right" : "left" }));
  const body = rep.rows.map((r) => rep.columns.map((c, i) => {
    const cell = { text: cellText(r.cells[i], c.kind), alignment: right(c) ? "right" : "left" };
    if (c.kind === "small") Object.assign(cell, { fontSize: 7.5, color: MUTED });
    if (i === 0 && r.accent) Object.assign(cell, { bold: true, color: r.accent });
    if (r.muted) cell.color = MUTED;
    return cell;
  }));
  return {
    ...base(rep.date, rep.title, wide, generated),
    content: [
      { text: rep.heading, fontSize: 18, bold: true },
      { text: rep.scope, color: MUTED, margin: [0, 2, 0, 12] },
      {
        table: { widths: rep.tiles.map(() => "*"), body: [rep.tiles.map(tile)] },
        layout: { hLineColor: LINE, vLineColor: LINE, hLineWidth: () => 0.6, vLineWidth: () => 0.6, fillColor: () => "#fafafa" },
        margin: [0, 0, 0, 12],
      },
      rep.rows.length ? {
        table: { headerRows: 1, dontBreakRows: true, widths: rep.columns.map((c) => c.width), body: [head, ...body] },
        layout: {
          hLineWidth: (i, node) => (i === 1 ? 0.8 : i === 0 || i === node.table.body.length ? 0 : 0.4),
          vLineWidth: () => 0, hLineColor: (i) => (i === 1 ? "#c4c4c8" : LINE),
          paddingTop: () => 4, paddingBottom: () => 4, paddingLeft: () => 4, paddingRight: () => 4,
          fillColor: (i) => (i > 0 && i % 2 === 0 ? "#fafafa" : null),
        },
      } : { text: "No rows match the current filters.", color: MUTED },
      { text: rep.note, fontSize: 7.5, color: MUTED, margin: [0, 10, 0, 0] },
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
  return (await pdfMake()).createPdf(summaryDoc(args)).download(fileName("ai-summary", args.date, "pdf"));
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
            { text: [{ text: "Check: ", bold: true, color: INK }, { text: check, color: verified || s.source !== "gemini" ? MUTED : WARN }], margin: [0, 3, 0, 0] },
            { text: "All figures are computed by the engine; the language model only writes them up.", margin: [0, 3, 0, 0] },
          ],
        }]] },
        layout: { hLineColor: LINE, vLineColor: LINE, hLineWidth: () => 0.6, vLineWidth: () => 0.6, fillColor: () => "#fafafa" },
      },
    ],
  };
}
