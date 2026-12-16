import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import { Close } from "./icons.jsx";
import { days, inr, niceDate, niceReason, num, sevLabel, STATUS_LABEL } from "./format.js";

// Hatched demand bars (red where demand went unmet) + stock line, with a y-axis.
function Chart({ hist }) {
  const W = 520, H = 220, L = 36, R = 8, T = 12, B = 26;
  const max = Math.max(1, ...hist.map((h) => Math.max(h.closing_stock, h.units_demanded)));
  const step = Math.pow(10, Math.floor(Math.log10(max)));
  const top = Math.ceil(max / step) * step;
  const x = (i) => L + ((i + 0.5) * (W - L - R)) / hist.length;
  const y = (v) => T + (1 - v / top) * (H - T - B);
  const bw = Math.max(3, ((W - L - R) / hist.length) * 0.62);
  const line = hist.map((h, i) => `${i ? "L" : "M"}${x(i)},${y(h.closing_stock)}`).join(" ");
  const ticks = [0, top / 2, top];
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="chart" role="img" aria-label="Stock and demand, last 28 days">
      <defs>
        <pattern id="hb" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
          <rect width="2.4" height="5" fill="#1f5cf0" />
        </pattern>
        <linearGradient id="area" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#1f5cf0" stopOpacity=".18" /><stop offset="1" stopColor="#1f5cf0" stopOpacity="0" />
        </linearGradient>
      </defs>
      {ticks.map((t) => (
        <g key={t}>
          <line className="grid-l" x1={L} x2={W - R} y1={y(t)} y2={y(t)} />
          <text className="axis" x={L - 6} y={y(t) + 3} textAnchor="end">{t.toLocaleString("en-IN")}</text>
        </g>
      ))}
      {hist.map((h, i) => (
        <rect key={i} x={x(i) - bw / 2} y={y(h.units_demanded)} width={bw} height={H - B - y(h.units_demanded)}
              rx="1.5" fill={h.units_sold < h.units_demanded ? "#dc2626" : "url(#hb)"} opacity={h.units_sold < h.units_demanded ? 0.85 : 0.55}>
          <title>{`${h.date}: demand ${h.units_demanded}, sold ${h.units_sold}, closing ${h.closing_stock}`}</title>
        </rect>
      ))}
      <path d={`${line} L${x(hist.length - 1)},${H - B} L${x(0)},${H - B} Z`} fill="url(#area)" />
      <path d={line} fill="none" stroke="#111214" strokeWidth="2" strokeLinejoin="round" />
      <text className="axis" x={L} y={H - 8}>{hist[0]?.date}</text>
      <text className="axis" x={W - R} y={H - 8} textAnchor="end">{hist.at(-1)?.date}</text>
    </svg>
  );
}

export default function PairDetail({ date, flag, onClose }) {
  const [d, setD] = useState(null);
  const closeRef = useRef(null);
  useEffect(() => {
    const back = document.activeElement; // return focus to the row on close
    closeRef.current?.focus();
    return () => back?.focus?.();
  }, []);
  useEffect(() => {
    let live = true;
    api.pair(date, flag.depot_id, flag.sku_id).then((r) => live && setD(r));
    const esc = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", esc);
    return () => { live = false; window.removeEventListener("keydown", esc); };
  }, [date, flag, onClose]);

  const po = flag.next_po;
  return (
    <>
      <div className="scrim" onClick={onClose} />
      <aside className="drawer" role="dialog" aria-modal="true" aria-label={`${flag.sku_name} at ${flag.city}`}>
        <div className="card-head">
          <div>
            <span className={`sev ${flag.severity || "OK"}`}>{flag.severity ? `${sevLabel(flag.severity)} · ${STATUS_LABEL[flag.status]}` : "Healthy"}</span>
            <h3 style={{ marginTop: 12 }}>{flag.sku_name}</h3>
            <div className="muted small" style={{ marginTop: 4 }}>{flag.city} ({flag.depot_id}) · {flag.category}</div>
          </div>
          <button ref={closeRef} className="icon-btn" onClick={onClose} aria-label="Close"><Close /></button>
        </div>

        <div className="kv">
          <div><div className="k">Closing stock</div><div className="v">{num(flag.closing_stock)}</div></div>
          <div><div className="k">Demand / day</div><div className="v">{num(flag.avg_daily_demand)}</div></div>
          <div><div className="k">Safety stock</div><div className="v">{num(flag.safety_stock)}</div></div>
          <div><div className="k">Order-up-to level</div><div className="v">{num(flag.order_up_to_level)}</div></div>
          <div><div className="k">Lead time (window)</div><div className="v">{flag.lead_time_days}d <span className="muted small">({flag.protection_window_days}d)</span></div></div>
          <div><div className="k">₹ impact</div><div className="v">{inr(flag.impact_inr)}</div></div>
        </div>

        {po && (
          <div className="summary-foot" style={{ marginTop: 0 }}>
            Next purchase order <b>{po.po_id}</b>: {num(po.quantity)} units, expected {niceDate(po.expected_arrival_date)}
            {po.days_overdue > 0 ? <span className="warn"> · {days(po.days_overdue)} overdue</span>
              : po.days_until_due === 0 ? " · due today" : ` · in ${days(po.days_until_due)}`}
          </div>
        )}

        <ul className="reasons">
          {flag.reasons.length ? flag.reasons.map((r, i) => <li key={i}>{niceReason(r)}</li>) : <li>No problem: stock covers the protection window and is within normal levels.</li>}
        </ul>

        <div className="card" style={{ marginTop: 16, padding: 18 }}>
          <div className="card-head" style={{ marginBottom: 8 }}>
            <h2 className="card-title" style={{ fontSize: 16 }}>Last 28 days</h2>
            <div className="legend">
              <span><i style={{ background: "#111214", height: 3 }} />Stock</span>
              <span><i style={{ background: "#1f5cf0", opacity: .55 }} />Demand</span>
              <span><i style={{ background: "#dc2626" }} />Unmet</span>
            </div>
          </div>
          {d ? <Chart hist={d.history} /> : <div className="skeleton" style={{ height: 180 }} />}
        </div>
      </aside>
    </>
  );
}
