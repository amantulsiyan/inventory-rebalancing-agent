"""Write the data-quality report to backend/output/dq_report.json."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine.clean import clean, dq_report  # noqa: E402
from engine.load import load_raw  # noqa: E402

out = Path(__file__).resolve().parents[1] / "output"
out.mkdir(exist_ok=True)
rep = dq_report(clean(load_raw()))
(out / "dq_report.json").write_text(json.dumps(rep, indent=2, default=str))
for i in rep["issues"]:
    print(f"{i['id']:<24} {i['count']:>5}  {i['action']}")
