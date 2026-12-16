import { useEffect, useState } from "react";
import { api } from "./api";
import { Calendar, Mark } from "./icons.jsx";
import Overview from "./Overview.jsx";
import Transfers from "./Transfers.jsx";
import DataQuality from "./DataQuality.jsx";

const TABS = ["Overview", "Transfers", "Data quality"];
const SLUG = { Overview: "overview", Transfers: "transfers", "Data quality": "data-quality" };
const SUB = {
  Overview: "Network status at the end of the selected day, using only data known on that day.",
  Transfers: "Depot-to-depot moves that cover shortages from another depot's spare stock.",
  "Data quality": "Problems found in the source files and how each one was handled. Covers the whole dataset.",
};

// The tab and date live in the URL (?tab=transfers&date=2026-11-30), so refresh and shared links keep the view.
const readUrl = () => {
  const q = new URLSearchParams(window.location.search);
  const tab = TABS.find((t) => SLUG[t] === q.get("tab")) || "Overview";
  const date = /^\d{4}-\d{2}-\d{2}$/.test(q.get("date") || "") ? q.get("date") : "";
  return { tab, date };
};

const prevDay = (d) => {
  const t = new Date(d + "T00:00:00Z");
  t.setUTCDate(t.getUTCDate() - 1);
  return t.toISOString().slice(0, 10);
};
export const fmtDate = (d) =>
  new Date(d + "T00:00:00Z").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });

export default function App() {
  const [meta, setMeta] = useState(null);
  const [date, setDate] = useState("");
  const [day, setDay] = useState(null);
  const [prev, setPrev] = useState(null);
  const [transfers, setTransfers] = useState(null);
  const [error, setError] = useState(null);
  const [tab, setTab] = useState(() => readUrl().tab);

  useEffect(() => {
    api.meta().then((m) => {
      setMeta(m);
      const d = readUrl().date;
      setDate(d && d >= m.min_date && d <= m.max_date ? d : m.max_date);
    }).catch((e) => setError(e.message));
    const onPop = () => { const u = readUrl(); setTab(u.tab); if (u.date) setDate(u.date); };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  useEffect(() => {
    if (!date) return;
    const url = `?tab=${SLUG[tab]}&date=${date}`;
    if (url !== window.location.search) {
      window.history[window.location.search ? "pushState" : "replaceState"](null, "", url);
    }
    document.title = `${tab} · ${fmtDate(date)} · stockpulse`;
  }, [tab, date]);

  useEffect(() => {
    if (!date || !meta) return;
    let live = true;
    setError(null); setDay(null); setTransfers(null); setPrev(null);
    api.flags(date).then((d) => live && setDay(d)).catch((e) => live && setError(e.message));
    api.transfers(date).then((t) => live && setTransfers(t)).catch((e) => live && setTransfers({ error: e.message }));
    if (date > meta.min_date) api.flags(prevDay(date)).then((p) => live && setPrev(p)).catch(() => {});
    return () => { live = false; };
  }, [date, meta]);

  return (
    <div className="shell">
      <header className="topbar">
        <a className="brand" href="?tab=overview" aria-label="stockpulse, go to Overview"
           onClick={(e) => { e.preventDefault(); setTab("Overview"); }}>
          <Mark />
          <span className="wordmark">stock<span>pulse</span><i className="live" aria-hidden="true" /></span>
        </a>
        <nav className="nav">
          {TABS.map((t) => (
            <button key={t} className={t === tab ? "active" : ""} aria-current={t === tab ? "page" : undefined} onClick={() => setTab(t)}>{t}</button>
          ))}
        </nav>
        <span className="tag">8 depots · 20 SKUs</span>
      </header>

      <div className="page-head">
        <div>
          <h1 className="page-title">{tab}</h1>
          <div className="page-sub">{SUB[tab]}</div>
        </div>
        {tab !== "Data quality" && <div className="controls">
          <span className="pill ghost">Analysis date</span>
          <label className="pill">
            <Calendar />
            <input type="date" value={date} min={meta?.min_date} max={meta?.max_date}
                   onChange={(e) => e.target.value && setDate(e.target.value)} aria-label="Analysis date" />
          </label>
        </div>}
      </div>

      {error && tab !== "Data quality" && <div className="error">{error}</div>}

      {tab === "Overview" && !error && <Overview date={date} day={day} prev={prev} transfers={transfers} meta={meta} />}
      {tab === "Transfers" && !error && <Transfers date={date} data={transfers} />}
      {tab === "Data quality" && <DataQuality date={date} />}
    </div>
  );
}
