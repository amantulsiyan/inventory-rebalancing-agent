"""FastAPI backend for the inventory rebalancing agent.

Run:  uvicorn main:app --reload   (from the backend/ folder)
Docs: http://localhost:8000/docs
"""
from __future__ import annotations

import hmac
import json
import logging
import os
import re
import threading
from contextlib import asynccontextmanager

from typing import Literal, Optional

import pandas as pd
from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware

from agent.agent import summarize
from engine.clean import clean, dq_report
from engine.flags import compute_pairs, flags_for
from engine.load import load_raw
from engine.rebalance import recommend
from engine.snapshot import snapshot

@asynccontextmanager
async def _lifespan(_app):
    _register_telegram_webhook()  # defined at the end of this file
    yield


app = FastAPI(title="Inventory Rebalancing Agent", version="1.0", lifespan=_lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"], allow_headers=["*"])

CD = clean(load_raw())
MIN_DATE, MAX_DATE = CD.inventory.date.min(), CD.inventory.date.max()


_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _date(d: str) -> pd.Timestamp:
    # Strict: "2026/11/30" or "2026-11-30T23:00" would otherwise be silently accepted
    if not isinstance(d, str) or not _DATE_RE.fullmatch(d.strip()):
        raise HTTPException(400, "date must be YYYY-MM-DD")
    try:
        ts = pd.Timestamp(d.strip()).normalize()
    except (ValueError, TypeError, AttributeError):  # e.g. 2026-02-30
        raise HTTPException(400, "date must be YYYY-MM-DD")
    if not (MIN_DATE <= ts <= MAX_DATE):
        raise HTTPException(400, f"date must be between {MIN_DATE.date()} and {MAX_DATE.date()}")
    return ts


# The web app asks for flags, transfers and the previous day's flags at once. Each date is worked out
# once: the first request computes it while others for the same date wait on that date's lock, so
# Render's small free CPU isn't split between identical calculations. Finished dates return at once,
# and a date being computed never holds up another date. There are only ~180 dates, so no eviction.
_RESULTS: dict = {}
_LOCKS: dict = {}
_LOCKS_GUARD = threading.Lock()


def _analyse(d: str):
    hit = _RESULTS.get(d)
    if hit is not None:
        return hit
    with _LOCKS_GUARD:
        lock = _LOCKS.setdefault(d, threading.Lock())
    with lock:
        if d not in _RESULTS:
            _RESULTS[d] = _compute(d)
    return _RESULTS[d]


def _compute(d: str):
    s = snapshot(CD, d)
    pairs = compute_pairs(s)
    day = flags_for(s)
    transfers = recommend(pairs, s.transfers)
    return day, transfers, pairs


_WELCOME = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>stockpulse · API</title>
<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,__MARK_URI__">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap">
<style>
:root{--canvas:#e9e9ea;--frame:#f4f4f5;--card:#fbfbfb;--line:#e7e7e9;--fg:#111214;--muted:#8a8d93;--blue:#1f5cf0;--blue-2:#4f8bff;--green:#18a34a;--orange:#f07a1a;
--shadow:0 1px 0 rgba(255,255,255,.9) inset,0 10px 30px -12px rgba(17,18,20,.12),0 2px 6px -2px rgba(17,18,20,.06);--pill-shadow:0 1px 0 #fff inset,0 4px 12px -4px rgba(17,18,20,.15);
font-family:Inter,system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--fg);background:var(--canvas);-webkit-font-smoothing:antialiased;font-feature-settings:"tnum" 1}
*{box-sizing:border-box}body{margin:0}
.shell{max-width:880px;margin:24px auto;background:var(--frame);border-radius:36px;padding:22px 28px 32px;box-shadow:0 30px 80px -40px rgba(0,0,0,.25);min-height:calc(100vh - 48px)}
.topbar{display:flex;align-items:center;gap:24px;justify-content:space-between}
.brand{display:flex;align-items:center;gap:11px}.brand svg{width:32px;height:32px;filter:drop-shadow(0 6px 10px rgba(17,18,20,.18))}
.wordmark{position:relative;font-size:23px;font-weight:700;letter-spacing:-.045em;line-height:1;padding-right:11px}.wordmark span{font-weight:400;color:#55585f}
.live{position:absolute;right:0;top:1px;width:6px;height:6px;border-radius:50%;background:linear-gradient(135deg,var(--blue-2),var(--orange))}
.live::after{content:"";position:absolute;inset:0;border-radius:50%;background:var(--orange);animation:live 2.4s ease-out infinite}
@keyframes live{from{transform:scale(1);opacity:.5}to{transform:scale(3);opacity:0}}@media (prefers-reduced-motion:reduce){.live::after{animation:none}}
.tag{display:inline-flex;align-items:center;gap:6px;padding:5px 10px;border-radius:10px;background:#fff;font-size:12.5px;box-shadow:var(--pill-shadow);border:1px solid var(--line);color:var(--muted);white-space:nowrap}
.tag i{width:7px;height:7px;border-radius:50%;background:var(--green)}
h1{font-size:44px;font-weight:500;letter-spacing:-.035em;margin:34px 0 0;line-height:1}.sub{color:var(--muted);font-size:14px;margin:10px 0 22px}
.card{background:var(--card);border-radius:26px;box-shadow:var(--shadow);border:1px solid rgba(255,255,255,.7);padding:24px 26px;margin-bottom:16px}
.card h2{font-size:21px;font-weight:500;letter-spacing:-.02em;margin:0 0 14px}
.row{display:flex;justify-content:space-between;gap:12px;padding:11px 0;border-top:1px solid var(--line);font-size:14px}.row:first-of-type{border-top:0}
.row span{color:var(--muted);text-align:right}a{color:var(--blue);text-decoration:none}a:hover{text-decoration:underline}
code{font-family:inherit;font-weight:500}
.btns{display:flex;gap:8px;flex-wrap:wrap}
.btn{display:inline-flex;align-items:center;padding:9px 14px;border-radius:14px;font-size:13.5px;border:1px solid var(--line);background:var(--card);box-shadow:var(--pill-shadow);color:var(--fg)}
.btn.primary{background:#1b1c1f;color:#fff;border-color:#1b1c1f;box-shadow:0 6px 14px -6px rgba(0,0,0,.6),0 1px 0 rgba(255,255,255,.15) inset}
.btn:hover{text-decoration:none;background:#fff}.btn.primary:hover{background:#000}
a:focus-visible{outline:2px solid var(--blue-2);outline-offset:3px;border-radius:10px}
@media (max-width:600px){.shell{margin:0;border-radius:0;padding:18px}h1{font-size:34px}.row{flex-direction:column;gap:2px}.row span{text-align:left}}
</style></head><body><div class="shell">
<header class="topbar"><div class="brand">__MARK__<span class="wordmark">stock<span>pulse</span><i class="live"></i></span></div>
<span class="tag"><i></i>API running</span></header>
<h1>API</h1>
<p class="sub">Backend for the stockpulse inventory rebalancing dashboard · data from __MIN__ to __MAX__</p>
<div class="card"><h2>Get started</h2><div class="btns">
<a class="btn primary" href="__APP__">Open dashboard</a><a class="btn" href="/docs">API reference</a><a class="btn" href="/api/health">Health check</a></div></div>
<div class="card"><h2>Endpoints</h2>
<div class="row"><a href="/api/meta"><code>/api/meta</code></a><span>Date range, depots and SKUs</span></div>
<div class="row"><code>/api/summary</code><span>Day summary for a date</span></div>
<div class="row"><code>/api/flags</code><span>Shortage and overstock flags</span></div>
<div class="row"><code>/api/transfers</code><span>Recommended transfers</span></div>
<div class="row"><code>/api/pairs</code> · <code>/api/pair</code><span>Depot–SKU pairs and detail</span></div>
<div class="row"><a href="/api/dq-report"><code>/api/dq-report</code></a><span>Data quality report</span></div>
</div></div></body></html>"""

_MARK = ('<svg viewBox="0 0 32 32" xmlns="http://www.w3.org/2000/svg"><defs><linearGradient id="g" x1="0" x2="1">'
         '<stop offset="0" stop-color="#4f8bff"/><stop offset="1" stop-color="#f07a1a"/></linearGradient></defs>'
         '<rect width="32" height="32" rx="10" fill="#111214"/><rect x="8" y="16" width="4" height="8" rx="2" fill="#fff" opacity=".45"/>'
         '<rect x="14" y="11" width="4" height="13" rx="2" fill="#fff"/><rect x="20" y="18" width="4" height="6" rx="2" fill="#fff" opacity=".45"/>'
         '<rect x="12.5" y="7" width="7" height="2.4" rx="1.2" fill="url(#g)"/></svg>')
APP_URL = os.getenv("APP_URL", "https://inventory-agent-app.onrender.com")


@app.get("/", include_in_schema=False)
def welcome():
    from fastapi.responses import HTMLResponse
    from urllib.parse import quote
    html = (_WELCOME.replace("__MARK_URI__", quote(_MARK)).replace("__MARK__", _MARK).replace("__APP__", APP_URL)
            .replace("__MIN__", str(MIN_DATE.date())).replace("__MAX__", str(MAX_DATE.date())))
    return HTMLResponse(html)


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


# ---------- Telegram bot (webhook mode, for deployment) ----------
# Locally the bot runs by polling (python bot.py). Deployed, Telegram posts each message here instead,
# which also wakes a sleeping free-tier server. bot.py is imported lazily: it imports this module.

def _webhook_secret() -> str:
    return os.getenv("TELEGRAM_WEBHOOK_SECRET", "").strip()


@app.post("/api/telegram/webhook", include_in_schema=False)
async def telegram_webhook(request: Request, background: BackgroundTasks,
                           x_telegram_bot_api_secret_token: str = Header(default="")):
    secret = _webhook_secret()
    if not secret or not os.getenv("TELEGRAM_BOT_TOKEN", "").strip():
        raise HTTPException(404, "Not Found")  # bot not configured on this server
    import bot
    if not hmac.compare_digest(x_telegram_bot_api_secret_token, bot.webhook_token(secret)):
        raise HTTPException(403, "bad secret")  # not from Telegram
    try:
        upd = await request.json()
    except ValueError:
        raise HTTPException(400, "body must be JSON")
    if not isinstance(upd, dict):
        raise HTTPException(400, "body must be a JSON object")
    # Reply after returning 200, so a slow AI summary never makes Telegram retry the update.
    background.add_task(bot.handle_update, bot.http(), upd)
    return {"ok": True}


def _register_telegram_webhook():
    """On Render, RENDER_EXTERNAL_URL is set automatically; PUBLIC_URL overrides it elsewhere."""
    base = os.getenv("PUBLIC_URL") or os.getenv("RENDER_EXTERNAL_URL")
    if not (base and _webhook_secret() and os.getenv("TELEGRAM_BOT_TOKEN", "").strip()):
        return

    def go():
        try:
            import bot
            bot.register_webhook(base, _webhook_secret())
        except Exception:
            logging.getLogger("bot").exception("could not register the Telegram webhook")

    threading.Thread(target=go, daemon=True).start()  # don't hold up startup on a network call

