"""Backtest: does a STOCKOUT_RISK flag come before a real stockout?

For every date D (from 1 Jul, so 28 days of demand history exist):
  * precision: of the RISK flags raised on D, how many saw a real stockout
    (closing 0 or unmet demand) within the protection window W;
  * recall: of the stockout *episodes* (first stockout day after >= 1 clean day),
    how many were preceded by a RISK or STOCKOUT flag in the W days before.
Also runs a sensitivity sweep on the service level z.
Writes backend/output/backtest.json.
"""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as C  # noqa: E402
from engine.clean import clean  # noqa: E402
from engine.flags import compute_pairs  # noqa: E402
from engine.load import load_raw  # noqa: E402
from engine.snapshot import snapshot  # noqa: E402


def run(cd, z):
    C.SERVICE_LEVEL_Z = z
    inv = cd.inventory
    so = inv.assign(out=(inv.closing_stock == 0) | (inv.units_sold < inv.units_demanded))
    out_days = set(map(tuple, so[so.out][["date", "depot_id", "sku_id"]].astype(str).values))
    frames = [compute_pairs(snapshot(cd, d)) for d in pd.date_range("2026-07-01", "2026-11-30")]
    p = pd.concat(frames)
    p["date"] = pd.to_datetime(p.date)

    # precision of RISK flags whose window ends within the data
    risk = p[(p.status == "STOCKOUT_RISK") & (p.date + pd.to_timedelta(p.protection_window_days, "D") <= "2026-11-30")]
    hit = [any((str((r.date + pd.Timedelta(days=k)).date()) + " 00:00:00", r.depot_id, r.sku_id) in out_days
               or (str((r.date + pd.Timedelta(days=k)).date()), r.depot_id, r.sku_id) in out_days
               for k in range(1, r.protection_window_days + 1)) for r in risk.itertuples()]
    # recall over stockout episodes
    s = so.sort_values(["depot_id", "sku_id", "date"])
    s["start"] = s.out & ~s.groupby(["depot_id", "sku_id"]).out.shift(fill_value=False)
    eps = s[s.start & (s.date >= "2026-07-08")]
    flagged = p[p.status != "OK"].set_index(["depot_id", "sku_id", "date"]).index
    fs = set(flagged)
    warned = [any((e.depot_id, e.sku_id, e.date - pd.Timedelta(days=k)) in fs for k in range(1, 7)) for e in eps.itertuples()]
    return {
        "z": z, "risk_flags": int(len(risk)), "risk_precision": round(sum(hit) / max(len(risk), 1), 3),
        "stockout_episodes": int(len(eps)), "episodes_warned_in_advance": int(sum(warned)),
        "recall": round(sum(warned) / max(len(eps), 1), 3),
        "avg_flags_per_day": round(len(p[p.status != "OK"]) / p.date.nunique(), 1),
    }


if __name__ == "__main__":
    cd = clean(load_raw())
    base = C.SERVICE_LEVEL_Z
    res = [run(cd, z) for z in (1.28, 1.65, 2.05)]
    C.SERVICE_LEVEL_Z = base
    out = Path(__file__).resolve().parents[1] / "output"
    out.mkdir(exist_ok=True)
    (out / "backtest.json").write_text(json.dumps(res, indent=2))
    for r in res:
        print(r)
