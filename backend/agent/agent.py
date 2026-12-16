"""Planner-summary agent.

Design:
  1. The deterministic engine computes every number (flags, transfers, utilisation).
  2. Gemini gets a compact, grounded briefing for the day, plus read-only tools to drill down
     (pair detail, recent trend, depot overview). It may call them (automatic function calling)
     to explain *why* something happened, e.g. a late PO or rising demand.
  3. A grounding check extracts every number from the summary and verifies it appears in the
     briefing or in a tool result. Unverified numbers are returned as warnings.
  4. If there is no API key, or the call fails, a deterministic template summary is returned,
     so the app always works.
Summaries are cached per date on disk to stay inside the free-tier rate limits.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any, Callable

import pandas as pd
from dotenv import load_dotenv

import config as C

from .prompts import SYSTEM_PROMPT, build_user_prompt

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
CACHE_DIR = Path(__file__).resolve().parents[1] / "output" / "summaries"


def _briefing(day: dict[str, Any], transfers: list[dict[str, Any]]) -> dict[str, Any]:
    """Compact JSON the LLM sees. Keep it small: free-tier token limits, and less room to wander."""
    keep = ["depot_id", "city", "sku_id", "sku_name", "status", "severity", "reasons", "closing_stock",
            "avg_daily_demand", "days_of_cover", "unmet_today", "in_transit_units", "days_to_stockout",
            "safety_stock", "excess_units", "stale_overdue_units", "next_po", "impact_inr"]
    return {
        "date": day["date"],
        "pairs_evaluated": day["pairs_evaluated"],
        "pairs_missing_data": day["pairs_missing_data"],
        "depots_missing_data": day.get("depots_missing_data", []),
        "pairs_low_history": day.get("pairs_low_history", 0),
        "counts": day["counts"],
        # Pre-computed so the LLM never has to count (it miscounted pairs vs depots in testing)
        "headline_facts": {
            st.lower() + "_items": sum(f["status"] == st for f in day["flags"])
            for st in ("STOCKOUT", "STOCKOUT_RISK", "OVERSTOCK")
        } | {
            "depots_with_" + st.lower(): sorted({f["city"] for f in day["flags"] if f["status"] == st})
            for st in ("STOCKOUT", "STOCKOUT_RISK", "OVERSTOCK")
        },
        "flags": [{k: f[k] for k in keep} for f in day["flags"]],
        "transfer_recommendations": [
            {k: t[k] for k in ["sku_name", "from_city", "to_city", "quantity", "transfer_lead_time_days",
                               "total_cost_inr", "value_protected_inr"]} for t in transfers],
        "depot_utilisation": [{"city": u["city"], "utilisation": u["utilisation"]} for u in day["depot_utilisation"]],
    }


def _numbers(text: str) -> list[str]:
    return re.findall(r"(?<![\w.])\d[\d,]*(?:\.\d+)?", text)


def _norm(n: str) -> set[str]:
    v = float(n.replace(",", ""))
    out = {f"{v:g}", str(round(v)), f"{v:.1f}"}
    if v < 1.5:  # 0.6 utilisation may be written as 60%
        out.add(str(round(v * 100)))
    return out


def grounding_check(summary: str, sources: list[Any]) -> list[str]:
    allowed: set[str] = set()
    for src in sources:
        for n in _numbers(json.dumps(src, default=str)):
            allowed |= _norm(n)
    bad = []
    for n in _numbers(summary):
        if not (_norm(n) & allowed):
            bad.append(n)
    return sorted(set(bad))


# A snake_case word that is one of the briefing's own field names means the model leaked JSON
# keys into prose (seen in testing: "(days_until_due: -4)").
_FIELD = re.compile(r"\b[a-z]+(?:_[a-z]+)+\b")
_FIELD_PAREN = re.compile(r"\s*\(`?(?:[a-z]+(?:_[a-z]+)+)`?\s*[:=][^)]*\)")


def _keys(o: Any, out: set[str] | None = None) -> set[str]:
    out = set() if out is None else out
    if isinstance(o, dict):
        for k, v in o.items():
            out.add(k)
            _keys(v, out)
    elif isinstance(o, list):
        for v in o:
            _keys(v, out)
    return out


def clean_text(summary: str, brief: dict[str, Any]) -> tuple[str, list[str]]:
    """Drop '(field_name: value)' asides, and report any other field names left in the prose."""
    text = _FIELD_PAREN.sub("", summary)
    keys = _keys(brief)
    leaked = sorted({w for w in _FIELD.findall(text) if w in keys})
    return text, leaked


def _fingerprint(brief: dict[str, Any]) -> str:
    """Cache key: changes when the inputs, prompt, or configured model chain changes."""
    models = [C.GEMINI_MODEL, *C.GEMINI_FALLBACK_MODELS]
    payload = SYSTEM_PROMPT + json.dumps({"models": models, "brief": brief}, sort_keys=True, default=str)
    return hashlib.sha1(payload.encode()).hexdigest()[:16]


def fallback_summary(day: dict[str, Any], transfers: list[dict[str, Any]]) -> str:
    fl = day["flags"]
    so = [f for f in fl if f["status"] == "STOCKOUT"]
    risk = [f for f in fl if f["status"] == "STOCKOUT_RISK"]
    over = [f for f in fl if f["status"] == "OVERSTOCK"]
    lines = [f"**Network status on {day['date']}:** {len(so)} stockouts, {len(risk)} at risk, "
             f"{len(over)} overstocked out of {day['pairs_evaluated']} depot-SKU pairs."]
    if so or risk:
        lines.append("\n**Needs action now:**")
        for f in (so + risk)[:6]:
            lines.append(f"- {f['severity'].capitalize()}: {f['sku_name']} in {f['city']} ({f['depot_id']}): "
                         f"{'; '.join(f['reasons'])}. Value at risk ₹{f['impact_inr']:,}.")
    if over:
        lines.append("\n**Excess stock:**")
        for f in over[:5]:
            lines.append(f"- {f['sku_name']} in {f['city']}: {f['days_of_cover']} days of cover, "
                         f"{f['excess_units']} units over limit (₹{f['impact_inr']:,}).")
    if transfers:
        lines.append("\n**Suggested transfers:**")
        for t in transfers[:5]:
            lines.append(f"- Move {t['quantity']} x {t['sku_name']} from {t['from_city']} to {t['to_city']} "
                         f"({t['transfer_lead_time_days']} day{'' if t['transfer_lead_time_days'] == 1 else 's'}, ₹{t['total_cost_inr']:,}).")
    lines.append("\n_Template summary (LLM unavailable)._")
    return "\n".join(lines)


def make_tools(cd, as_of: pd.Timestamp, pairs: pd.DataFrame) -> tuple[list[Callable], list[Any]]:
    """Read-only tools for Gemini. Every result is logged so the grounding check can see it.
    All tools only look at data dated <= as_of."""
    log: list[Any] = []
    inv = cd.inventory[cd.inventory.date <= as_of]

    def get_pair_detail(depot_id: str, sku_id: str) -> dict:
        """Full metrics for one depot-SKU on the analysis date: stock, demand, cover, in-transit POs,
        safety stock, projection and reasons."""
        r = pairs[(pairs.depot_id == depot_id) & (pairs.sku_id == sku_id)]
        res = r.iloc[0].to_dict() if len(r) else {"error": "unknown depot_id/sku_id"}
        res = json.loads(json.dumps(res, default=str))
        log.append(res)
        return res

    def get_recent_trend(depot_id: str, sku_id: str, days: int = 14) -> dict:
        """Daily closing stock, units demanded and units sold for the last `days` days (max 28)
        up to the analysis date, plus the change in average demand vs the previous period."""
        days = max(1, min(int(days), 28))
        h = inv[(inv.depot_id == depot_id) & (inv.sku_id == sku_id)].tail(days * 2)
        cur, prev = h.tail(days), h.head(max(len(h) - days, 0))
        res = {
            "daily": [{"date": d.strftime("%Y-%m-%d"), "closing": int(c), "demanded": int(dm), "sold": int(s)}
                      for d, c, dm, s in zip(cur.date, cur.closing_stock, cur.units_demanded, cur.units_sold)],
            "avg_demand_recent": round(float(cur.units_demanded.mean()), 1) if len(cur) else None,
            "avg_demand_previous": round(float(prev.units_demanded.mean()), 1) if len(prev) else None,
        }
        log.append(res)
        return res

    def get_depot_overview(depot_id: str) -> dict:
        """All 20 SKUs at one depot on the analysis date: status, stock, days of cover."""
        r = pairs[pairs.depot_id == depot_id][["sku_id", "sku_name", "status", "closing_stock", "days_of_cover"]]
        res = {"depot_id": depot_id, "skus": json.loads(r.to_json(orient="records"))}
        log.append(res)
        return res

    return [get_pair_detail, get_recent_trend, get_depot_overview], log


def summarize(cd, day: dict[str, Any], transfers: list[dict[str, Any]], pairs: pd.DataFrame,
              refresh: bool = False) -> dict[str, Any]:
    date = day["date"]
    cache = CACHE_DIR / f"{date}.json"
    brief = _briefing(day, transfers)
    fp = _fingerprint(brief)
    if cache.exists() and not refresh:
        cached = json.loads(cache.read_text(encoding="utf-8"))
        if cached.get("fingerprint") == fp:
            return cached
    key = os.getenv("GEMINI_API_KEY", "").strip()
    result: dict[str, Any] = {"date": date, "model": None, "source": "template", "tool_calls": [],
                              "unverified_numbers": [], "leaked_fields": [],
                              "error": None, "fingerprint": fp}
    if not key:
        result["error"] = "GEMINI_API_KEY not set in backend/.env"
        result["summary"] = fallback_summary(day, transfers)
        return result  # don't cache the fallback

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=key)
        resp, used_model, last_err = None, None, None
        # Free-tier models are often briefly overloaded (503) or rate-limited (429):
        # retry with backoff, then fall back to the next free-tier model.
        for model in [C.GEMINI_MODEL, *C.GEMINI_FALLBACK_MODELS]:
            for attempt in range(C.GEMINI_RETRIES_PER_MODEL):
                tools, log = make_tools(cd, pd.Timestamp(date), pairs)
                try:
                    chat = client.chats.create(model=model, config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_PROMPT,
                        temperature=0.2,
                        tools=tools,
                        automatic_function_calling=types.AutomaticFunctionCallingConfig(maximum_remote_calls=6),
                    ))
                    resp = chat.send_message(build_user_prompt(brief))
                    if not (resp.text or "").strip():
                        raise RuntimeError("empty response from Gemini")
                    used_model = model
                    break
                except Exception as e:  # noqa: BLE001
                    last_err = e
                    msg = str(e)
                    if "404" in msg or "NOT_FOUND" in msg:
                        break  # model retired / not available on this key: try the next one
                    if not any(code in msg for code in ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "empty")):
                        raise  # auth / bad request: don't retry
                    time.sleep(2 * (attempt + 1))
            if used_model:
                break
        if not used_model:
            raise last_err or RuntimeError("Gemini unavailable")
        text, leaked = clean_text(resp.text.strip(), brief)
        history = chat.get_history(curated=False)
        calls = []
        for h in history or []:
            for part in getattr(h, "parts", None) or []:
                fc = getattr(part, "function_call", None)
                if fc:
                    calls.append({"name": fc.name, "args": dict(fc.args or {})})
        result.update(summary=text, model=used_model, source="gemini", tool_calls=calls,
                      unverified_numbers=grounding_check(text, [brief, *log]), leaked_fields=leaked)
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception as e:  # noqa: BLE001 - any API failure falls back to the template
        err = f"{type(e).__name__}: {e}"[:300]
        # a failed Regenerate keeps the saved summary for this date rather than dropping to the template
        if refresh and cache.exists():
            cached = json.loads(cache.read_text(encoding="utf-8"))
            if cached.get("fingerprint") == fp:
                return {**cached, "refresh_error": err}
        result["error"] = err
        result["summary"] = fallback_summary(day, transfers)
    return result
