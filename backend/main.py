"""FastAPI backend for the inventory rebalancing agent.

Run:  uvicorn main:app --reload   (from the backend/ folder)
Docs: http://localhost:8000/docs
"""
from __future__ import annotations

import json

from functools import lru_cache
from typing import Literal, Optional

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from agent.agent import summarize
from engine.clean import clean, dq_report
from engine.flags import compute_pairs, flags_for
from engine.load import load_raw
from engine.rebalance import recommend
from engine.snapshot import snapshot

app = FastAPI(title="Inventory Rebalancing Agent", version="1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"], allow_headers=["*"])

CD = clean(load_raw())
MIN_DATE, MAX_DATE = CD.inventory.date.min(), CD.inventory.date.max()


def _date(d: str) -> pd.Timestamp:
    try:
        ts = pd.Timestamp(d).normalize()
    except (ValueError, TypeError, AttributeError):  # AttributeError: "" parses to NaT, which has no normalize()
        raise HTTPException(400, "date must be YYYY-MM-DD")
    if not (MIN_DATE <= ts <= MAX_DATE):
        raise HTTPException(400, f"date must be between {MIN_DATE.date()} and {MAX_DATE.date()}")
    return ts


@lru_cache(maxsize=256)
def _analyse(d: str):
    s = snapshot(CD, d)
    pairs = compute_pairs(s)
    day = flags_for(s)
    transfers = recommend(pairs, s.transfers)
    return day, transfers, pairs


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/meta")
def meta():
    """Date range, depots and SKUs (for frontend filters)."""
    return {
        "min_date": MIN_DATE.strftime("%Y-%m-%d"), "max_date": MAX_DATE.strftime("%Y-%m-%d"),
        "depots": CD.depots.to_dict("records"), "skus": CD.skus.to_dict("records"),
    }


@app.get("/api/flags")
def get_flags(
    date: str = Query(..., description="Analysis date, YYYY-MM-DD"),
    status: Optional[Literal["STOCKOUT", "STOCKOUT_RISK", "OVERSTOCK"]] = None,
    severity: Optional[Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]] = None,
    depot_id: Optional[str] = None,
    sku_id: Optional[str] = None,
):
    """Flagged depot-SKU pairs for a date, sorted by severity and then value at risk."""
    day, _, _ = _analyse(_date(date).strftime("%Y-%m-%d"))
    fl = day["flags"]
    for k, v in (("status", status), ("severity", severity), ("depot_id", depot_id), ("sku_id", sku_id)):
        if v:
            fl = [f for f in fl if f[k] == v]
    return {**day, "flags": fl}


@app.get("/api/pairs")
def get_pairs(date: str = Query(..., description="Analysis date, YYYY-MM-DD")):
    """Every depot-SKU pair evaluated on the date, including OK ones (status "OK", severity null)."""
    _, _, pairs = _analyse(_date(date).strftime("%Y-%m-%d"))
    return {"date": _date(date).strftime("%Y-%m-%d"), "pairs": json.loads(pairs.to_json(orient="records"))}


@app.get("/api/summary")
def get_summary(date: str = Query(...), refresh: bool = False):
    """Plain-English planner summary from the Gemini agent (cached per date; template fallback)."""
    d = _date(date).strftime("%Y-%m-%d")
    day, transfers, pairs = _analyse(d)
    return summarize(CD, day, transfers, pairs, refresh=refresh)


@app.get("/api/transfers")
def get_transfers(date: str = Query(...)):
    """Stretch goal: recommended stock transfers between depots."""
    d = _date(date).strftime("%Y-%m-%d")
    _, transfers, _ = _analyse(d)
    return {"date": d, "transfers": transfers,
            "total_cost_inr": sum(t["total_cost_inr"] for t in transfers),
            "total_value_protected_inr": sum(t["value_protected_inr"] for t in transfers)}


@app.get("/api/pair")
def get_pair(date: str, depot_id: str, sku_id: str, days: int = 28):
    """Metrics plus recent history (up to the date) for one depot-SKU."""
    d = _date(date)
    _, _, pairs = _analyse(d.strftime("%Y-%m-%d"))
    r = pairs[(pairs.depot_id == depot_id) & (pairs.sku_id == sku_id)]
    if r.empty:
        raise HTTPException(404, "no data for that depot/SKU on this date")
    h = CD.inventory[(CD.inventory.depot_id == depot_id) & (CD.inventory.sku_id == sku_id)
                     & (CD.inventory.date <= d)].tail(max(1, min(days, 90)))
    hist = h.assign(date=h.date.dt.strftime("%Y-%m-%d"))[
        ["date", "opening_stock", "units_received", "units_demanded", "units_sold", "closing_stock"]]
    # to_json turns NaN (e.g. no projected stockout day) into null, which plain json.dumps rejects
    return {"metrics": json.loads(r.iloc[0].to_json()), "history": hist.to_dict("records")}


@app.get("/api/dq-report")
def get_dq():
    """Data-quality issues found and how they were handled."""
    return dq_report(CD)
