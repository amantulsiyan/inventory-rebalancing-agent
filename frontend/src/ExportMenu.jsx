import { useEffect, useRef, useState } from "react";
import { Download } from "./icons.jsx";

const FORMATS = [
  ["pdf", "PDF", "To print or share"],
  ["xlsx", "Excel", ".xlsx, numbers stay numbers"],
  ["csv", "CSV", "Plain text, any tool"],
];

// One Download button for every table. `build` returns the report (see report.js); each format uses the same layout.
export default function ExportMenu({ build, disabled, label = "Download" }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const ref = useRef(null);

  useEffect(() => {
    if (!open) return;
    const away = (e) => { if (!ref.current?.contains(e.target)) setOpen(false); };
    const key = (e) => { if (e.key === "Escape") { setOpen(false); ref.current?.querySelector("button")?.focus(); } };
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", key);
    ref.current?.querySelector('[role="menuitem"]')?.focus();
    return () => { document.removeEventListener("mousedown", away); document.removeEventListener("keydown", key); };
  }, [open]);

  const pick = async (fmt) => {
    setOpen(false);
    setBusy(true);
    try {
      const { downloadReport } = await import("./report.js");
      await downloadReport(build(), fmt);
    } finally { setBusy(false); }
  };

  const onMenuKey = (e) => {
    const items = [...ref.current.querySelectorAll('[role="menuitem"]')];
    const i = items.indexOf(document.activeElement);
    if (e.key === "ArrowDown") { e.preventDefault(); items[(i + 1) % items.length].focus(); }
    if (e.key === "ArrowUp") { e.preventDefault(); items[(i - 1 + items.length) % items.length].focus(); }
  };

  return (
    <div className="export" ref={ref}>
      <button className="btn" onClick={() => setOpen((o) => !o)} disabled={disabled || busy}
              aria-haspopup="menu" aria-expanded={open}
              title={disabled ? "No rows to download" : "Download this table as PDF, Excel or CSV"}>
        <Download />{busy ? "Preparing…" : label}
      </button>
      {open && (
        <div className="export-menu" role="menu" onKeyDown={onMenuKey}>
          {FORMATS.map(([fmt, name, hint]) => (
            <button key={fmt} role="menuitem" onClick={() => pick(fmt)}>
              <span className="fmt">{fmt}</span>
              <span><b>{name}</b><small>{hint}</small></span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
