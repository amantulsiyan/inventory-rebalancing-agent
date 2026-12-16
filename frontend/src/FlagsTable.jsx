import { useEffect, useMemo, useState } from "react";
import { api } from "./api";
import { flagRank, num, SEV_RANK, sevLabel, STATUS_LABEL } from "./format.js";
import PairDetail from "./PairDetail.jsx";
import { Download } from "./icons.jsx";

const COLS = [
  ["severity", "Severity"], ["status", "Status"], ["city", "Depot"], ["sku_name", "Product"],
  ["closing_stock", "Stock", true], ["avg_daily_demand", "Demand / day", true], ["days_of_cover", "Cover (d)", true],
  ["in_transit_units", "In transit", true], ["days_to_stockout", "Days to 0", true], ["impact_inr", "₹ impact", true],
];

export default function FlagsTable({ date, flags, evaluated, meta, depot, setDepot }) {
  const [f, setF] = useState({ status: "", severity: "", q: "" });
  const [sort, setSort] = useState({ key: "severity", dir: 1 });
  const [selected, setSelected] = useState(null);
  const [showAll, setShowAll] = useState(false);
  const [all, setAll] = useState(null); // every pair for this date, fetched when "Show all pairs" is on
  const [allErr, setAllErr] = useState(null);

  useEffect(() => { setAll(null); setAllErr(null); }, [date]);
  useEffect(() => {
    if (!showAll || all) return;
    let live = true;
    api.pairs(date).then((r) => live && setAll(r.pairs)).catch((e) => live && setAllErr(e.message));
    return () => { live = false; };
  }, [showAll, all, date]);

  const source = showAll && all ? all : flags;

  const rows = useMemo(() => {
    const q = f.q.trim().toLowerCase();
    const r = source.filter((x) =>
      (!f.status || x.status === f.status) && (!f.severity || x.severity === f.severity) &&
      (!depot || x.depot_id === depot) &&
      (!q || `${x.sku_name} ${x.sku_id} ${x.category} ${x.city}`.toLowerCase().includes(q)));
    const val = (x) => (sort.key === "severity" ? flagRank(x)
      : sort.key === "days_to_stockout" && x.closing_stock === 0 ? 0 // shown as "Out": already at zero
      : x[sort.key]);
    return [...r].sort((a, b) => {
      const va = val(a), vb = val(b);
      if (va == null && vb == null) return 0;
      if (va == null) return 1;
      if (vb == null) return -1;
      return (va > vb ? 1 : va < vb ? -1 : 0) * sort.dir;
    });
  }, [source, f, sort, depot]);

  const [pdfBusy, setPdfBusy] = useState(false);
  const exportPdf = async () => {
    const parts = [
      f.status && `status: ${STATUS_LABEL[f.status]}`,
      f.severity && `severity: ${sevLabel(f.severity)}`,
      depot && `depot: ${meta.depots.find((d) => d.depot_id === depot)?.city}`,
      f.q && `search: "${f.q}"`,
    ].filter(Boolean);
    setPdfBusy(true);
    try {
      const { downloadFlagsPdf } = await import("./pdf.js");
      await downloadFlagsPdf({ date, rows, showAll, filters: parts.length ? `Filtered by ${parts.join(", ")}` : "No filters applied" });
    } finally { setPdfBusy(false); }
  };

  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const clickSort = (key) => setSort((s) => ({ key, dir: s.key === key ? -s.dir : 1 }));

  return (
    <>
      <div className="card-head">
        <h2 className="card-title">{showAll ? "All depot-SKUs" : "Flagged depot-SKUs"}</h2>
        <div className="head-actions">
          <span className="card-note">
            {rows.length} of {source.length} shown · {showAll ? `${flags.length} flagged` : `${(evaluated ?? meta.depots.length * meta.skus.length) - flags.length} pairs healthy`}
          </span>
          <button className="btn" onClick={exportPdf} disabled={pdfBusy || rows.length === 0}
                  title={rows.length ? "Download the table as shown (filters and sort) as a PDF" : "No rows to download"}>
            <Download />{pdfBusy ? "Preparing…" : "Download PDF"}
          </button>
        </div>
      </div>
      <div className="filters">
        <select className="select" value={f.status} onChange={set("status")} aria-label="Status">
          <option value="">All statuses</option>
          <option value="STOCKOUT">Stockout</option>
          <option value="STOCKOUT_RISK">At risk</option>
          <option value="OVERSTOCK">Overstock</option>
          {showAll && <option value="OK">Healthy</option>}
        </select>
        <select className="select" value={f.severity} onChange={set("severity")} aria-label="Severity">
          <option value="">All severities</option>
          {Object.keys(SEV_RANK).map((s) => <option key={s} value={s}>{s[0] + s.slice(1).toLowerCase()}</option>)}
        </select>
        <select className="select" value={depot} onChange={(e) => setDepot(e.target.value)} aria-label="Depot">
          <option value="">All depots</option>
          {meta.depots.map((d) => <option key={d.depot_id} value={d.depot_id}>{d.city}</option>)}
        </select>
        {depot && (
          <button type="button" className="filter-chip" onClick={() => setDepot("")} aria-label="Clear depot filter">
            Depot: {meta.depots.find((d) => d.depot_id === depot)?.city} <span aria-hidden>✕</span>
          </button>
        )}
        <input className="search" placeholder="Search product, category or city" value={f.q} onChange={set("q")} />
        <label className="toggle">
          <input type="checkbox" checked={showAll}
                 onChange={(e) => { setShowAll(e.target.checked); if (!e.target.checked && f.status === "OK") setF({ ...f, status: "" }); }} />
          Show all pairs
        </label>
      </div>
      {showAll && !all && !allErr && <p className="muted small">Loading all pairs…</p>}
      {allErr && <div className="error">{allErr}</div>}
      {source.length === 0 ? <p className="muted">No problems flagged on this date.</p> : rows.length === 0 ? (
        <p className="muted">No {showAll ? "pairs" : "flags"} match these filters.{" "}
          <button type="button" className="link-btn" onClick={() => { setF({ status: "", severity: "", q: "" }); setDepot(""); }}>
            Clear filters
          </button>
        </p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>{COLS.map(([k, l, n]) => (
                <th key={k} className={n ? "num" : ""}
                    aria-sort={sort.key === k ? (sort.dir === 1 ? "ascending" : "descending") : "none"}>
                  <button type="button" className="th-btn" onClick={() => clickSort(k)}>
                    {l}{sort.key === k ? (sort.dir === 1 ? " ↑" : " ↓") : ""}
                  </button>
                </th>))}
              </tr>
            </thead>
            <tbody>
              {rows.map((x) => (
                <tr key={x.depot_id + x.sku_id} onClick={() => setSelected(x)} tabIndex={0}
                    onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setSelected(x); } }}
                    aria-label={`${x.sku_name} at ${x.city}, ${x.severity ? `${x.severity.toLowerCase()} ${STATUS_LABEL[x.status].toLowerCase()}` : "healthy"}. Open details`}
                    className={`clickable ${selected === x ? "sel" : ""} ${x.status === "OK" ? "ok-row" : ""}`}>
                  <td>{x.severity ? <span className={`sev ${x.severity}`}>{sevLabel(x.severity)}</span> : <span className="muted">—</span>}</td>
                  <td className="status">{STATUS_LABEL[x.status]}</td>
                  <td>{x.city}</td>
                  <td style={{ whiteSpace: "nowrap" }}>{x.sku_name}</td>
                  {COLS.slice(4).map(([k]) => (
                    <td key={k} className="num">{k === "impact_inr" ? `₹${num(x[k])}`
                      : k === "days_to_stockout" && x.closing_stock === 0 ? <span className="warn">Out</span>
                      : num(x[k])}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {selected && <PairDetail date={date} flag={selected} onClose={() => setSelected(null)} />}
    </>
  );
}
