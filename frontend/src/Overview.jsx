import { useMemo, useRef, useState } from "react";
import { Bulb, Down, Up } from "./icons.jsx";
import { inr, inrShort, sevLabel } from "./format.js";
import FlagsTable from "./FlagsTable.jsx";
import Summary from "./Summary.jsx";

const isShort = (f) => f.status === "STOCKOUT" || f.status === "STOCKOUT_RISK";

function Delta({ now, before, goodWhenDown = true, fmt = (x) => x }) {
  if (before == null) return null;
  const d = now - before;
  if (d === 0) return <span className="delta flat">no change vs prev. day</span>;
  const up = d > 0;
  const cls = up ? (goodWhenDown ? "up-bad" : "up-good") : (goodWhenDown ? "down-good" : "up-bad");
  return <span className={`delta ${cls}`}>{up ? <Up /> : <Down />}<span className="sr-only">{up ? "up " : "down "}</span>{fmt(Math.abs(d))} vs prev. day</span>;
}

function CardHead({ title, note }) {
  return (
    <div className="card-head">
      <h2 className="card-title">{title}</h2>
      {note && <span className="card-note">{note}</span>}
    </div>
  );
}

const onKey = (fn) => (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); fn(); } };

/* ---- Flags by depot: hatched column chart ---- */
function DepotChart({ day, meta, depot, pickDepot }) {
  const [hover, setHover] = useState("");
  const missing = new Set(day.depots_missing_data || []);
  const rows = useMemo(() => meta.depots.map((d) => {
    const fl = day.flags.filter((f) => f.depot_id === d.depot_id);
    return {
      ...d,
      short: fl.filter(isShort).length,
      out: fl.filter((f) => f.status === "STOCKOUT").length,
      over: fl.filter((f) => f.status === "OVERSTOCK").length,
      impact: fl.reduce((s, f) => s + f.impact_inr, 0),
      total: fl.length,
    };
  }), [day, meta]);
  const max = Math.max(4, ...rows.map((r) => r.total));
  const top = rows.reduce((a, b) => (b.impact > a.impact ? b : a), rows[0]);
  const hot = hover || depot || (top.total > 0 ? top.depot_id : ""); // nothing to highlight on a clean day
  const PLOT = 190; // px available for bars
  const step = Math.ceil(max / 4); // whole-number ticks, at most 4 of them
  const ticks = Array.from({ length: Math.floor(max / step) }, (_, i) => (i + 1) * step);
  const hr = rows.find((r) => r.depot_id === hot);
  const hi = rows.indexOf(hr);
  const n = rows.length;

  return (
    <div className="card span-8">
      <CardHead title="Flags by depot" note={depot ? `Filtering the table to ${rows.find((r) => r.depot_id === depot)?.city}` : null} />
      <div className="chart-scroll">
        <div className="cols" onMouseLeave={() => setHover("")}>
          <div className="yaxis">
            {ticks.map((t) => <span key={t} style={{ bottom: (t / max) * PLOT }}>{t}</span>)}
          </div>
          {rows.map((r) => {
            const none = missing.has(r.depot_id);
            return (
              <div key={r.depot_id} role="button" tabIndex={0} aria-pressed={r.depot_id === depot}
                   className={`col ${r.depot_id === hot ? "hot" : ""} ${none ? "nodata" : ""}`}
                   onClick={() => pickDepot(r.depot_id)} onKeyDown={onKey(() => pickDepot(r.depot_id))}
                   onMouseEnter={() => setHover(r.depot_id)} onFocus={() => setHover(r.depot_id)} onBlur={() => setHover("")}
                   aria-label={none ? `${r.city}: no data on this date` : `${r.city}: ${r.total} flag${r.total === 1 ? "" : "s"}. Show in table`}>
                <div className="lbl">{r.city}</div>
                <div className="num">{none ? "—" : r.total}</div>
                {none ? <div className="nodata-lbl">no data</div> : (
                  <div className="bars">
                    <div className={`seg short ${r.depot_id === hot ? "solid" : ""}`} style={{ height: (r.short / max) * PLOT }} />
                    <div className={`seg over ${r.depot_id === hot ? "solid" : ""}`} style={{ height: (r.over / max) * PLOT }} />
                    {r.total > 0 && <div className="marker" />}
                  </div>
                )}
              </div>
            );
          })}
          {hr && !missing.has(hr.depot_id) && (
            <div className="chart-tip" style={{
              // anchor to the column's left edge for the first columns, right edge for the last, centre otherwise
              left: `calc(40px + (100% - 40px) * ${(hi < 2 ? hi : hi > n - 3 ? hi + 1 : hi + 0.5) / n})`,
              transform: `translate(${hi < 2 ? "8px" : hi > n - 3 ? "calc(-100% - 8px)" : "-50%"}, -100%)`,
              top: 290 - (hr.total / max) * PLOT - 22,
            }}>
              <span className="tag">
                <b>{hr.city}</b>&nbsp;·&nbsp;{hr.total === 0 ? "no flags" : <>
                  {hr.out} stockout · {hr.short - hr.out} at risk · {hr.over} overstock&nbsp;|&nbsp;<b>{inr(hr.impact)}</b></>}
              </span>
            </div>
          )}
        </div>
      </div>
      <div className="card-head" style={{ marginTop: 14, marginBottom: 0 }}>
        <div className="legend">
          <span><i style={{ background: "var(--blue)" }} />Shortage (stockout / at risk)</span>
          <span><i style={{ background: "var(--pink)" }} />Overstock</span>
        </div>
        <span className="card-note">{depot ? "Click the column again to clear the filter" : "Click a depot to see its flags"}</span>
      </div>
    </div>
  );
}

/* ---- Shortage exposure with striped meters ---- */
function ValueCard({ day, prev, transfers }) {
  const short = day.flags.filter(isShort).reduce((s, f) => s + f.impact_inr, 0);
  const prevShort = prev?.flags.filter(isShort).reduce((s, f) => s + f.impact_inr, 0);
  const lost = day.flags.reduce((s, f) => s + f.unmet_today * f.unit_cost_inr, 0);
  const excess = day.flags.filter((f) => f.status === "OVERSTOCK").reduce((s, f) => s + f.impact_inr, 0);
  const prot = transfers?.total_value_protected_inr || 0;
  const rows = [
    ["Lost sales today", lost, "red"],
    ["Excess capital tied up", excess, "pink"],
    ["Recoverable by transfers", prot, "green"],
  ];
  const mx = Math.max(1, short, ...rows.map((r) => r[1]));
  return (
    <div className="card span-4">
      <CardHead title="Shortage exposure" />
      <div style={{ display: "flex", alignItems: "center", gap: 14, flexWrap: "wrap" }}>
        <div className="big xl">{inrShort(short)}</div>
        <Delta now={short} before={prevShort} fmt={inrShort} />
      </div>
      <div className="card-note" style={{ marginTop: 6 }}>Stock value needed to cover stockouts and at-risk items</div>
      <div className="divider" />
      {rows.map(([k, v, c]) => (
        <div className="meter" key={k}>
          <div className="meter-row"><span>{k}</span><span>{inr(v)}</span></div>
          <div className="track"><div className={`fill ${c}`} style={{ width: `${Math.max(v > 0 ? 3 : 0, (v / mx) * 100)}%` }} /></div>
        </div>
      ))}
    </div>
  );
}

/* ---- Dot-matrix stat cards ---- */
function SeverityDots({ day, prev }) {
  const sevs = ["CRITICAL", "HIGH", "MEDIUM", "LOW"];
  const counts = sevs.map((s) => day.flags.filter((f) => f.severity === s).length);
  const top = Math.max(...counts);
  const peak = counts.filter((c) => c === top).length === 1 ? sevs[counts.indexOf(top)] : null;
  return (
    <div className="card span-4">
      <CardHead title="Open flags" />
      <div className="dotstat">
        <div className="big">{day.flags.length}</div>
        <div className="dots">
          {top > 0 && peak && <span className="peak tag">Most: <b>&nbsp;{sevLabel(peak)}</b></span>}
          {sevs.map((s, i) => (
            <div key={s} style={{ textAlign: "center" }}>
              <div className="group">
                {Array.from({ length: Math.max(2, Math.min(counts[i], 12)) }).map((_, k) => (
                  <span key={k} className={`dot ${k < counts[i] ? `c-${s}` : "empty"}`} />
                ))}
              </div>
              <div className="cap">{{ CRITICAL: "crit", HIGH: "high", MEDIUM: "med", LOW: "low" }[s]}</div>
            </div>
          ))}
        </div>
        <div className="vs">
          <div className="muted">vs prev. day</div>
          <div className="v">{prev ? (({ 1: "+", "-1": "\u2212" })[Math.sign(day.flags.length - prev.flags.length)] ?? "") + Math.abs(day.flags.length - prev.flags.length) : "—"}</div>
        </div>
      </div>
      <div className="card-note" style={{ marginTop: 14 }}>
        {counts.map((c, i) => `${c} ${sevs[i].toLowerCase()}`).join(" · ")} · {day.pairs_evaluated} pairs checked
        {day.pairs_missing_data > 0 && <span className="warn"> · {day.pairs_missing_data} missing data</span>}
      </div>
    </div>
  );
}

const UNITS_PER_DOT = 10;

function CategoryDots({ day, meta }) {
  // categories sorted by unmet units, so the dot columns read in the same order as the note below them
  const byCat = [...new Set(meta.skus.map((s) => s.category))]
    .map((c) => [c, day.flags.filter((f) => f.category === c).reduce((s, f) => s + f.unmet_today, 0)])
    .sort((a, b) => b[1] - a[1]);
  const cats = byCat.map(([c]) => c);
  const units = byCat.map(([, u]) => u);
  const unmet = units.reduce((a, b) => a + b, 0);
  const top = Math.max(...units);
  const peakI = units.filter((u) => u === top).length === 1 ? units.indexOf(top) : -1;
  return (
    <div className="card span-4">
      <CardHead title="Unmet demand" />
      <div className="dotstat">
        <div>
          <div className="big">{unmet.toLocaleString("en-IN")}</div>
          <div className="card-note" style={{ marginTop: 8 }}>units today</div>
        </div>
        <div className="dots">
          {top > 0 && peakI >= 0 && <span className="peak tag">Most: <b>&nbsp;{cats[peakI]}</b></span>}
          {cats.map((c, i) => {
            const n = Math.min(12, Math.ceil(units[i] / UNITS_PER_DOT));
            return (
              <div key={c} className="group" title={`${c}: ${units[i]} units unmet`} role="img" aria-label={`${c}: ${units[i]} units unmet`}>
                {Array.from({ length: Math.max(2, n) }).map((_, k) => (
                  <span key={k} className="dot" style={{ background: k < n ? "var(--red)" : "#e6e7ea" }} />
                ))}
              </div>
            );
          })}
        </div>
      </div>
      <div className="card-note" style={{ marginTop: 14 }}>
        {unmet ? <>
          {byCat.filter(([, u]) => u > 0).map(([c, u]) => `${c} ${u.toLocaleString("en-IN")}`).join(" · ")}
          <span className="muted"> · each dot ≈ {UNITS_PER_DOT} units</span>
        </> : "Every order was filled today"}
      </div>
    </div>
  );
}

function Insight({ transfers, shortages }) {
  const [pick, setPick] = useState(0);
  const t = transfers?.transfers || [];
  if (!transfers) return <div className="card span-4 insight"><p>Loading…</p></div>;
  if (transfers.error) return <div className="card span-4 insight"><p>Couldn't load transfers: {transfers.error}</p></div>;
  if (!t.length) {
    return (
      <div className="card span-4 insight">
        <span className="tag"><Bulb />&nbsp;Insights</span>
        <div className="big">0</div>
        <h4>No transfers needed today.</h4>
        <p>{shortages ? "No shortage can be covered by another depot's spare stock in time and at a sensible cost."
          : "There are no stockouts or at-risk items to cover."}</p>
      </div>
    );
  }
  const shown = t.slice(0, 5);
  const m = shown[Math.min(pick, shown.length - 1)];
  const label = shown.length > 1 ? `Move ${Math.min(pick, shown.length - 1) + 1} of ${shown.length}` : "Top move";
  return (
    <div className="card span-4 insight">
      <span className="tag"><Bulb />&nbsp;Insights</span>
      <div className="big">{inrShort(transfers.total_value_protected_inr)}</div>
      <h4>Protected by {t.length} transfer{t.length > 1 ? "s" : ""} costing {inr(transfers.total_cost_inr)}.</h4>
      <p>{label}: {m.quantity.toLocaleString("en-IN")} × {m.sku_name} from {m.from_city} to {m.to_city},
        arriving in {m.transfer_lead_time_days} day{m.transfer_lead_time_days > 1 ? "s" : ""}.</p>
      {shown.length > 1 && (
        <div className="prog" role="group" aria-label="Show another transfer">
          {shown.map((x, i) => (
            <button key={i} type="button" className={i === pick ? "on" : ""} aria-pressed={i === pick}
                    aria-label={`Transfer ${i + 1}: ${x.sku_name}, ${x.from_city} to ${x.to_city}`}
                    onClick={() => setPick(i)} />
          ))}
        </div>
      )}
    </div>
  );
}

function Notices({ day, meta }) {
  const missing = (day.depots_missing_data || []).map((id) => meta.depots.find((d) => d.depot_id === id)?.city || id);
  const notes = [];
  if (day.pairs_low_history > 0) {
    notes.push("Less than 7 days of demand history on this date, so overstock checks are paused. Stockouts are still flagged.");
  }
  if (missing.length) notes.push(`No inventory data for ${missing.join(", ")} on this date. ${missing.length > 1 ? "These depots are" : "This depot is"} not checked.`);
  if (!notes.length) return null;
  return <div className="card span-12 notice">{notes.map((n) => <div key={n}>{n}</div>)}</div>;
}

export default function Overview({ date, day, prev, transfers, meta }) {
  const [depot, setDepot] = useState("");
  const tableRef = useRef(null);
  const pickDepot = (id) => {
    const next = id === depot ? "" : id;
    setDepot(next);
    if (next) tableRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  };
  if (!day || !meta) {
    return (
      <div className="grid">
        {[8, 4, 4, 4, 4].map((s, i) => (
          <div key={i} className={`card span-${s}`} style={{ minHeight: 220 }}>
            <div className="skeleton" style={{ width: "40%" }} /><div className="skeleton" /><div className="skeleton" style={{ width: "70%" }} />
          </div>
        ))}
      </div>
    );
  }
  return (
    <div className="grid">
      <Notices day={day} meta={meta} />
      <DepotChart day={day} meta={meta} depot={depot} pickDepot={pickDepot} />
      <ValueCard day={day} prev={prev} transfers={transfers} />
      <SeverityDots day={day} prev={prev} />
      <CategoryDots day={day} meta={meta} />
      <Insight key={date} transfers={transfers} shortages={day.flags.filter(isShort).length} />
      <div className="card span-12" ref={tableRef} style={{ scrollMarginTop: 16 }}>
        <FlagsTable date={date} flags={day.flags} evaluated={day.pairs_evaluated} meta={meta} depot={depot} setDepot={setDepot} />
      </div>
      <div className="card span-12"><Summary date={date} /></div>
    </div>
  );
}
