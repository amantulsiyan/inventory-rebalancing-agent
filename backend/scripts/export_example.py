"""Save flags, transfers and the AI summary for a date to examples/ (default 2026-11-30).

Usage: python backend/scripts/export_example.py [YYYY-MM-DD] [--refresh]
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from fastapi.testclient import TestClient  # noqa: E402

from main import app  # noqa: E402

date = next((a for a in sys.argv[1:] if not a.startswith("--")), "2026-11-30")
refresh = "--refresh" in sys.argv
c = TestClient(app)
out = ROOT / "examples"
out.mkdir(exist_ok=True)
flags = c.get("/api/flags", params={"date": date}).json()
transfers = c.get("/api/transfers", params={"date": date}).json()
summary = c.get("/api/summary", params={"date": date, "refresh": refresh}).json()
(out / f"{date}_flags.json").write_text(json.dumps(flags, indent=2, ensure_ascii=False), encoding="utf-8")
(out / f"{date}_transfers.json").write_text(json.dumps(transfers, indent=2, ensure_ascii=False), encoding="utf-8")
(out / f"{date}_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
(out / f"{date}_summary.md").write_text(
    f"# AI summary for {date}\n\nSource: {summary['source']} {summary.get('model') or ''}\n\n{summary['summary']}\n", encoding="utf-8")
print(f"{len(flags['flags'])} flags, {len(transfers['transfers'])} transfers, summary source={summary['source']}"
      + (f" ({summary['error']})" if summary.get("error") else ""))
