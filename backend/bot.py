"""Telegram bot for the inventory rebalancing agent.

Uses the same engine and Gemini agent as the API (it imports main.py), over Telegram long polling,
so it needs no public URL.

Run:  python bot.py   (from the backend/ folder; needs TELEGRAM_BOT_TOKEN in backend/.env)
"""
from __future__ import annotations

import html
import logging
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx
from dotenv import load_dotenv
from fastapi import HTTPException

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

import main  # noqa: E402  (loads and cleans the data once)
from agent.agent import summarize  # noqa: E402

log = logging.getLogger("bot")
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
API = f"https://api.telegram.org/bot{TOKEN}"
MAX_LEN = 4000  # Telegram's limit is 4096 characters
LATEST = main.MAX_DATE.strftime("%Y-%m-%d")
EARLIEST = main.MIN_DATE.strftime("%Y-%m-%d")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SEV_ICON = {"CRITICAL": "🔴", "HIGH": "🟠", "MEDIUM": "🟡", "LOW": "🔵"}
STATUS_LABEL = {"STOCKOUT": "Stockout", "STOCKOUT_RISK": "Stockout risk", "OVERSTOCK": "Overstock"}

HELP = f"""<b>StockPulse — inventory rebalancing bot</b>

Data covers <b>{EARLIEST}</b> to <b>{LATEST}</b>. Leave out the date to use {LATEST}.

/summary [date] — AI summary for planners
/flags [date] [filter] — flagged depot-SKU pairs. Filter by status (stockout, risk, overstock), severity (critical, high, medium, low), depot (D01 or Mumbai) or SKU (S004)
/transfers [date] — recommended transfers between depots
/pair &lt;depot&gt; &lt;sku&gt; [date] — detail and last 7 days for one pair, e.g. <code>/pair D01 S004</code>
/depots — depot list
/skus — SKU list
/dates — the date range

Example: <code>/flags 2026-11-30 critical</code>"""


# ---------- formatting ----------

def esc(s: Any) -> str:
    return html.escape(str(s), quote=False)


def inr(v: float) -> str:
    """Indian digit grouping: 110140 -> ₹1,10,140."""
    v = round(float(v or 0))
    s = str(abs(v))
    if len(s) > 3:
        head, groups = s[:-3], []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        s = ",".join(([head] if head else []) + groups) + "," + s[-3:]
    return ("-₹" if v < 0 else "₹") + s


def num(v: Any) -> str:
    if v is None:
        return "—"
    v = float(v)
    return f"{v:,.0f}" if v == int(v) else f"{v:,.1f}"


def md_to_html(text: str) -> str:
    """The agent writes light Markdown (###, **bold**, - bullets); Telegram wants HTML."""
    out = []
    for line in esc(text).splitlines():
        m = re.match(r"^\s*#{1,6}\s+(.*)$", line)
        if m:
            line = f"\n<b>{m.group(1)}</b>"
        line = re.sub(r"^\s*[-*]\s+", "• ", line)
        line = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", line)
        out.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


def chunks(text: str, n: int = MAX_LEN) -> list[str]:
    """Split on line breaks so HTML tags (which never span lines here) stay balanced."""
    parts, cur = [], ""
    for line in text.split("\n"):
        while len(line) > n:  # a single very long line: hard split
            if cur:
                parts.append(cur)
                cur = ""
            parts.append(line[:n])
            line = line[n:]
        if len(cur) + len(line) + 1 > n:
            parts.append(cur)
            cur = line
        else:
            cur = f"{cur}\n{line}" if cur else line
    if cur:
        parts.append(cur)
    return parts or [""]


# ---------- data ----------

class UserError(Exception):
    pass


def parse_date(tok: str | None) -> str:
    if not tok or tok.lower() in ("latest", "today"):
        return LATEST
    if not DATE_RE.match(tok):
        raise UserError(f"“{esc(tok)}” is not a date. Use YYYY-MM-DD, between {EARLIEST} and {LATEST}.")
    try:
        return main._date(tok).strftime("%Y-%m-%d")
    except HTTPException as e:
        raise UserError(esc(str(e.detail)[:1].upper() + str(e.detail)[1:]))


def split_args(args: list[str]) -> tuple[str, list[str]]:
    """Pull an optional date out of the arguments, wherever it is."""
    dates = [a for a in args if DATE_RE.match(a) or a.lower() in ("latest", "today")]
    if len(dates) > 1:
        raise UserError("Give at most one date.")
    rest = [a for a in args if a not in dates]
    return parse_date(dates[0] if dates else None), rest


def depot_id(tok: str) -> str | None:
    t = tok.lower()
    for d in main.CD.depots.to_dict("records"):
        if t in (str(d["depot_id"]).lower(), str(d["city"]).lower()):
            return d["depot_id"]
    return None


def sku_id(tok: str) -> str | None:
    t = tok.lower()
    for s in main.CD.skus.to_dict("records"):
        if t == str(s["sku_id"]).lower():
            return s["sku_id"]
    return None


def flag_line(f: dict[str, Any]) -> str:
    sev = f.get("severity")
    head = (f"{SEV_ICON.get(sev, '⚪')} <b>{esc(f['sku_name'])}</b> · {esc(f['city'])} "
            f"({esc(f['depot_id'])}/{esc(f['sku_id'])})")
    body = (f"{STATUS_LABEL.get(f['status'], f['status'])}, {esc((sev or '').lower())} · stock {num(f['closing_stock'])}, "
            f"demand {num(f['avg_daily_demand'])}/day · impact {inr(f['impact_inr'])}")
    return f"{head}\n   {body}"


# ---------- commands ----------

def cmd_flags(args: list[str]) -> str:
    d, rest = split_args(args)
    day, _, _ = main._analyse(d)
    fl, labels = day["flags"], []
    status_words = {"stockout": "STOCKOUT", "stockouts": "STOCKOUT", "out": "STOCKOUT", "risk": "STOCKOUT_RISK",
                    "at-risk": "STOCKOUT_RISK", "overstock": "OVERSTOCK", "over": "OVERSTOCK"}
    for a in rest:
        al = a.lower()
        if al in status_words:
            fl = [f for f in fl if f["status"] == status_words[al]]
        elif al.upper() in SEV_ICON:
            fl = [f for f in fl if f["severity"] == al.upper()]
        elif depot_id(a):
            fl = [f for f in fl if f["depot_id"] == depot_id(a)]
        elif sku_id(a):
            fl = [f for f in fl if f["sku_id"] == sku_id(a)]
        else:
            raise UserError(f"I don't know the filter “{esc(a)}”. Try stockout, risk, overstock, critical, "
                            "a depot (D01 or Mumbai) or a SKU (S004).")
        labels.append(a)
    c = day["counts"]["by_status"]
    head = (f"<b>Flags for {d}</b>" + (f" · filter: {esc(' '.join(labels))}" if labels else "") +
            f"\n{day['pairs_evaluated']} pairs checked · {c.get('STOCKOUT', 0)} stockout · "
            f"{c.get('STOCKOUT_RISK', 0)} at risk · {c.get('OVERSTOCK', 0)} overstock")
    if not fl:
        return head + "\n\nNo flags match." if labels else head + "\n\nNo flags: every pair is healthy."
    shown = fl[:15]
    more = f"\n\n…and {len(fl) - 15} more. Narrow it down with a filter." if len(fl) > 15 else ""
    return head + f"\n\nShowing {len(shown)} of {len(fl)}:\n\n" + "\n\n".join(flag_line(f) for f in shown) + more


def cmd_transfers(args: list[str]) -> str:
    d, rest = split_args(args)
    if rest:
        raise UserError("/transfers takes only a date.")
    _, tr, _ = main._analyse(d)
    if not tr:
        return f"<b>Transfers for {d}</b>\n\nNo transfers recommended: no depot has spare stock where another is short."
    lines = [f"<b>Transfers for {d}</b>",
             f"{len(tr)} recommended · cost {inr(sum(t['total_cost_inr'] for t in tr))} · "
             f"value protected {inr(sum(t['value_protected_inr'] for t in tr))}", ""]
    for t in tr:
        lines.append(f"🚚 <b>{esc(t['from_city'])} → {esc(t['to_city'])}</b>: {num(t['quantity'])} × {esc(t['sku_name'])} "
                     f"({t['cases']} cases, {t['transfer_lead_time_days']}d)\n"
                     f"   cost {inr(t['total_cost_inr'])}, protects {inr(t['value_protected_inr'])}\n"
                     f"   <i>{esc(t['why'])}</i>\n")
    return "\n".join(lines).rstrip()


def cmd_summary(args: list[str]) -> str:
    d, rest = split_args(args)
    if rest:
        raise UserError("/summary takes only a date.")
    day, tr, pairs = main._analyse(d)
    s = summarize(main.CD, day, tr, pairs)
    src = "Gemini" if s.get("source") == "gemini" else "template (AI unavailable)"
    return f"<b>Summary for {d}</b>\n\n{md_to_html(s['summary'])}\n\n<i>Source: {esc(src)}</i>"


def cmd_pair(args: list[str]) -> str:
    d, rest = split_args(args)
    dep = next((depot_id(a) for a in rest if depot_id(a)), None)
    sku = next((sku_id(a) for a in rest if sku_id(a)), None)
    if len(rest) == 2 and not (dep and sku):
        bad = rest[0] if not dep else rest[1]
        raise UserError(f"I don't know “{esc(bad)}”. See /depots and /skus.")
    if len(rest) != 2 or not dep or not sku:
        raise UserError("Usage: <code>/pair D01 S004 [date]</code> (depot ID or city, then SKU ID). See /depots and /skus.")
    try:
        r = main.get_pair(d, dep, sku, days=7)
    except HTTPException as e:
        raise UserError(esc(str(e.detail)[:1].upper() + str(e.detail)[1:]))
    m = r["metrics"]
    sev = m.get("severity")
    lines = [f"{SEV_ICON.get(sev, '🟢')} <b>{esc(m['sku_name'])} · {esc(m['city'])}</b> ({d})",
             f"Status: {STATUS_LABEL.get(m['status'], 'Healthy')}" + (f", {sev.lower()}" if sev else ""),
             f"Closing stock {num(m['closing_stock'])} · demand {num(m['avg_daily_demand'])}/day · "
             f"cover {num(m['days_of_cover'])} days",
             f"Safety stock {num(m['safety_stock'])} · order-up-to {num(m['order_up_to_level'])} · "
             f"lead time {m['lead_time_days']}d", f"Impact {inr(m['impact_inr'])}"]
    if m.get("reasons"):
        lines += ["", "<b>Why</b>"] + [f"• {esc(x)}" for x in m["reasons"]]
    lines += ["", "<b>Last 7 days</b>", "<pre>Date        Open  Recv  Dem  Sold Close"]
    for h in r["history"]:
        lines.append(f"{h['date']} {h['opening_stock']:>5} {h['units_received']:>5} {h['units_demanded']:>4} "
                     f"{h['units_sold']:>5} {h['closing_stock']:>5}")
    lines[-1] += "</pre>"
    return "\n".join(lines)


def cmd_depots(_: list[str]) -> str:
    return "<b>Depots</b>\n" + "\n".join(f"<code>{esc(d['depot_id'])}</code> {esc(d['city'])}"
                                          for d in main.CD.depots.to_dict("records"))


def cmd_skus(_: list[str]) -> str:
    return "<b>SKUs</b>\n" + "\n".join(f"<code>{esc(s['sku_id'])}</code> {esc(s['sku_name'])}"
                                        for s in main.CD.skus.to_dict("records"))


def cmd_dates(_: list[str]) -> str:
    return f"Data covers <b>{EARLIEST}</b> to <b>{LATEST}</b>."


COMMANDS = {"start": lambda a: HELP, "help": lambda a: HELP, "flags": cmd_flags, "transfers": cmd_transfers,
            "summary": cmd_summary, "pair": cmd_pair, "depots": cmd_depots, "skus": cmd_skus, "dates": cmd_dates}
MENU = {"inline_keyboard": [[{"text": "📝 Summary", "callback_data": "summary"},
                             {"text": "🚩 Flags", "callback_data": "flags"}],
                            [{"text": "🚚 Transfers", "callback_data": "transfers"},
                             {"text": "🔴 Critical only", "callback_data": "flags critical"}]]}
SLOW = {"summary"}


def handle_text(text: str) -> str:
    """Turn one message into a reply. Pure function: easy to test without Telegram."""
    text = (text or "").strip()
    if not text.startswith("/"):
        return "Send a command, e.g. /summary or /flags. /help lists them all."
    parts = text.split()
    name = parts[0][1:].split("@")[0].lower()  # "/flags@MyBot" in groups
    fn = COMMANDS.get(name)
    if not fn:
        return f"Unknown command /{esc(name)}. /help lists them all."
    try:
        return fn(parts[1:])
    except UserError as e:
        return f"⚠️ {e}"
    except Exception:  # never let one bad request kill the bot
        log.exception("command failed: %s", text)
        return "⚠️ Something went wrong on my side. Please try again."


# ---------- Telegram plumbing ----------

def tg(client: httpx.Client, method: str, **params) -> dict:
    r = client.post(f"{API}/{method}", json=params, timeout=40)
    data = r.json()
    if not data.get("ok"):
        log.warning("%s failed: %s", method, data.get("description"))
    return data


def reply(client: httpx.Client, chat_id: int, text: str, menu: bool = False) -> None:
    parts = chunks(text)
    for i, p in enumerate(parts):
        extra = {"reply_markup": MENU} if menu and i == len(parts) - 1 else {}
        res = tg(client, "sendMessage", chat_id=chat_id, text=p, parse_mode="HTML",
                 disable_web_page_preview=True, **extra)
        if not res.get("ok"):  # bad HTML should never lose the message: resend as plain text
            tg(client, "sendMessage", chat_id=chat_id, text=re.sub(r"<[^>]+>", "", html.unescape(p)), **extra)


def process(client: httpx.Client, upd: dict) -> None:
    try:
        _process(client, upd)
    except Exception:  # a worker thread's error would otherwise vanish silently
        log.exception("update %s failed", upd.get("update_id"))


def _process(client: httpx.Client, upd: dict) -> None:
    if "callback_query" in upd:
        cq = upd["callback_query"]
        tg(client, "answerCallbackQuery", callback_query_id=cq["id"])
        chat, text = cq["message"]["chat"]["id"], "/" + cq.get("data", "help")
    elif "message" in upd and "text" in upd["message"]:
        chat, text = upd["message"]["chat"]["id"], upd["message"]["text"]
    else:
        return
    name = text.split()[0][1:].split("@")[0].lower() if text.startswith("/") else ""
    if name in SLOW:
        tg(client, "sendChatAction", chat_id=chat, action="typing")
    reply(client, chat, handle_text(text), menu=name in ("start", "help"))


def run() -> None:
    if not TOKEN:
        raise SystemExit("TELEGRAM_BOT_TOKEN is not set in backend/.env")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # its request log would print the token in URLs
    pool = ThreadPoolExecutor(max_workers=4)
    with httpx.Client() as client:
        me = tg(client, "getMe")
        if not me.get("ok"):
            raise SystemExit("Telegram rejected the token: " + str(me.get("description")))
        tg(client, "deleteWebhook")  # polling and a webhook can't both be active
        tg(client, "setMyCommands", commands=[
            {"command": "summary", "description": "AI summary for a date"},
            {"command": "flags", "description": "Flagged pairs, with optional filters"},
            {"command": "transfers", "description": "Recommended transfers"},
            {"command": "pair", "description": "One depot-SKU: /pair D01 S004"},
            {"command": "depots", "description": "Depot list"},
            {"command": "skus", "description": "SKU list"},
            {"command": "help", "description": "How to use the bot"}])
        log.info("bot @%s is live (data %s to %s)", me["result"]["username"], EARLIEST, LATEST)
        offset = 0
        while True:
            try:
                res = client.post(f"{API}/getUpdates", json={"offset": offset, "timeout": 30}, timeout=40).json()
            except httpx.HTTPError as e:
                log.warning("polling error (%s); retrying", type(e).__name__)
                time.sleep(3)
                continue
            for upd in res.get("result", []):
                offset = upd["update_id"] + 1
                pool.submit(process, client, upd)


if __name__ == "__main__":
    run()
