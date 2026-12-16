import ExportMenu from "./ExportMenu.jsx";
import { inr, inrShort, STATUS_LABEL } from "./format.js";
import { transfersReport } from "./report.js";

export default function Transfers({ date, data }) {
  if (!data) return <div className="card"><div className="skeleton" /><div className="skeleton" style={{ width: "60%" }} /></div>;
  if (data.error) return <div className="error">Couldn't load transfers: {data.error}</div>;
  const t = data.transfers;
  const units = t.reduce((s, x) => s + x.quantity, 0);
  return (
    <div className="grid">
      {[["Recommended transfers", t.length], ["Units to move", units.toLocaleString("en-IN")],
        ["Transfer cost", inrShort(data.total_cost_inr)], ["Value protected", inrShort(data.total_value_protected_inr)]].map(([k, v]) => (
        <div key={k} className="card span-3">
          <div className="card-note">{k}</div>
          <div className="big" style={{ fontSize: 40, marginTop: 10 }}>{v}</div>
        </div>
      ))}
      <div className="card span-12">
        <div className="card-head">
          <h2 className="card-title">Transfer plan</h2>
          <div className="head-actions">
            <span className="card-note">Whole cases only · donors keep stock above their own order-up-to level · cost ≤ 25% of unit cost</span>
            <ExportMenu build={() => transfersReport({ date, data })} disabled={!t.length} />
          </div>
        </div>
        {!t.length ? <p className="muted">No transfers recommended for this date.</p> : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Product</th><th>From</th><th>To</th><th className="num">Quantity</th><th className="num">Lead time</th>
                  <th className="num">Cost</th><th className="num">Value protected</th><th>Why</th></tr>
              </thead>
              <tbody>
                {t.map((x, i) => (
                  <tr key={i}>
                    <td><b style={{ fontWeight: 500 }}>{x.sku_name}</b></td>
                    <td>{x.from_city}{x.donor_is_overstocked && <>{" "}<span className="chip">overstock</span></>}</td>
                    <td>{x.to_city} <span className={`sev ${x.receiver_severity}`} style={{ marginLeft: 6 }}>
                      {STATUS_LABEL[x.receiver_status]}</span></td>
                    <td className="num">{x.quantity.toLocaleString("en-IN")} <span className="muted small">({x.cases} case{x.cases === 1 ? "" : "s"})</span></td>
                    <td className="num">{x.transfer_lead_time_days} day{x.transfer_lead_time_days > 1 ? "s" : ""}</td>
                    <td className="num">{inr(x.total_cost_inr)}</td>
                    <td className="num">{inr(x.value_protected_inr)}</td>
                    <td className="small muted" style={{ maxWidth: 420 }}>{x.why.replace(/Rs /g, "₹")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
