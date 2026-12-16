import { useEffect, useState } from "react";
import { api } from "./api";
import ExportMenu from "./ExportMenu.jsx";
import { niceDate } from "./format.js";
import { dataQualityReport } from "./report.js";

// Human-readable titles for the backend's issue IDs
const TITLES = {
  INV_DUPLICATE_ROWS: "Duplicate inventory rows",
  INV_BLANK_CLOSING: "Blank closing stock",
  INV_MISSING_DAYS: "Missing days",
  INV_CONTINUITY_BREAK: "Opening ≠ previous closing",
  INV_DEMAND_SPIKES: "Demand spikes",
  INV_NEGATIVE_QTY: "Negative quantities",
  INV_OTHER_MISSING: "Other missing values",
  INV_SOLD_GT_DEMANDED: "Sold more than demanded",
  INV_IDENTITY_BROKEN: "Stock balance mismatch",
  INV_CONFLICTING_KEYS: "Conflicting duplicate rows",
  PO_EXTREME_DELAY: "Extreme PO delays",
  PO_OPEN_AT_END: "POs not yet arrived",
  PO_OVERDUE_AT_END: "Overdue open POs",
  PO_DUPLICATE_ID: "Duplicate PO IDs",
  PO_BAD_QTY: "Invalid PO quantity",
  PO_BAD_DATES: "Invalid PO dates",
  RECEIPT_PO_MISMATCH: "Receipts without matching PO",
};

export default function DataQuality({ date }) {
  const [r, setR] = useState(null);
  useEffect(() => { api.dq().then(setR); }, []);
  if (!r) return <div className="card"><div className="skeleton" /><div className="skeleton" style={{ width: "60%" }} /></div>;
  return (
    <div className="grid">
      <div className="card span-4">
        <div className="card-note">Rows after cleaning</div>
        <div className="big" style={{ fontSize: 40, marginTop: 10 }}>{r.rows_after_cleaning.toLocaleString("en-IN")}</div>
      </div>
      <div className="card span-4">
        <div className="card-note">Issue types found</div>
        <div className="big" style={{ fontSize: 40, marginTop: 10 }}>{r.issues.length}</div>
      </div>
      <div className="card span-4">
        <div className="card-note">Date range</div>
        <div className="big" style={{ fontSize: 28, marginTop: 18 }}>{r.date_range.map(niceDate).join(" → ")}</div>
      </div>
      <div className="card span-12">
        <div className="card-head">
          <h2 className="card-title">Issues and how they were handled</h2>
          <ExportMenu build={() => dataQualityReport({ date, r, titles: TITLES })} disabled={!r.issues.length} />
        </div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Issue</th><th>File</th><th className="num">Count</th><th>Handling</th></tr></thead>
            <tbody>
              {r.issues.map((i) => (
                <tr key={i.id}>
                  <td><div style={{ fontWeight: 500 }}>{TITLES[i.id] || i.id}</div><div className="small muted">{i.description}</div></td>
                  <td className="small muted">{i.file}</td>
                  <td className="num"><b style={{ fontWeight: 500 }}>{i.count}</b></td>
                  <td className="small" style={{ maxWidth: 480 }}>{i.action}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
