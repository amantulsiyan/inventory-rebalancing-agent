import { useMemo, useState } from "react";
import { num, SEV_RANK, STATUS_LABEL, STATUS_RANK } from "./format.js";
import PairDetail from "./PairDetail.jsx";

const COLS = [
  ["severity", "Severity"], ["status", "Status"], ["city", "Depot"], ["sku_name", "Product"],
  ["closing_stock", "Stock", true], ["avg_daily_demand", "Demand / day", true], ["days_of_cover", "Cover (d)", true],
  ["in_transit_units", "In transit", true], ["days_to_stockout", "Days to 0", true], ["impact_inr", "₹ impact", true],
];

export default function FlagsTable({ date, flags, meta, depot, setDepot }) {
  const [f, setF] = useState({ status: "", severity: "", q: "" });
  const [sort, setSort] = useState({ key: "severity", dir: 1 });
  const [selected, setSelected] = useState(null);

  const rows = useMemo(() => {
    const q = f.q.toLowerCase();
    const r = flags.filter((x) =>
      (!f.status || x.status === f.status) && (!f.severity || x.severity === f.severity) &&
      (!depot || x.depot_id === depot) &&
      (!q || `${x.sku_name} ${x.sku_id} ${x.category} ${x.city}`.toLowerCase().includes(q)));
    const val = (x) => (sort.key === "severity"
      ? SEV_RANK[x.severity] * 1e12 + STATUS_RANK[x.status] * 1e10 - x.impact_inr
      : x[sort.key]);
    return [...r].sort((a, b) => {
      const va = val(a), vb = val(b);
      if (va == null && vb == null) return 0;
      if (va == null) return 1;
      if (vb == null) return -1;
      return (va > vb ? 1 : va < vb ? -1 : 0) * sort.dir;
    });
  }, [flags, f, sort, depot]);

  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const clickSort = (key) => setSort((s) => ({ key, dir: s.key === key ? -s.dir : 1 }));

  return (
    <>
      <div className="card-head">
        <h2 className="card-title">Flagged depot-SKUs</h2>
        <span className="card-note">{rows.length} of {flags.length} shown · {meta.depots.length * meta.skus.length - flags.length} pairs healthy</span>
      </div>
      <div className="filters">
        <select className="select" value={f.status} onChange={set("status")} aria-label="Status">
          <option value="">All statuses</option>
          <option value="STOCKOUT">Stockout</option>
          <option value="STOCKOUT_RISK">At risk</option>
          <option value="OVERSTOCK">Overstock</option>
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
      </div>
      {flags.length === 0 ? <p className="muted">No problems flagged on this date.</p> : rows.length === 0 ? (
        <p className="muted">No flags match these filters.</p>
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
                    aria-label={`${x.sku_name} at ${x.city}, ${x.severity.toLowerCase()} ${STATUS_LABEL[x.status].toLowerCase()}. Open details`}
                    className={`clickable ${selected === x ? "sel" : ""}`}>
                  <td><span className={`sev ${x.severity}`}>{x.severity[0] + x.severity.slice(1).toLowerCase()}</span></td>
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
