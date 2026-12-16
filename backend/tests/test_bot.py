"""Telegram bot replies, tested without Telegram (handle_text is a pure function)."""
import re

import pytest

import bot

TAGS = ("b", "i", "pre", "code")


def balanced(text: str) -> bool:
    return all(c.count(f"<{t}>") == c.count(f"</{t}>") for c in bot.chunks(text) for t in TAGS)


@pytest.mark.parametrize("v,want", [(0, "₹0"), (999, "₹999"), (1000, "₹1,000"), (110140, "₹1,10,140"),
                                    (12345678, "₹1,23,45,678"), (-2069, "-₹2,069")])
def test_inr_indian_grouping(v, want):
    assert bot.inr(v) == want


@pytest.mark.parametrize("cmd", ["/start", "/help", "/flags", "/flags critical", "/flags 2026-11-30 mumbai",
                                 "/flags overstock D02", "/transfers", "/pair D01 S004", "/pair mumbai s004 2026-11-30",
                                 "/depots", "/skus", "/dates", "/flags@SomeBot critical", "/FLAGS CRITICAL"])
def test_commands_answer_with_valid_html(cmd):
    out = bot.handle_text(cmd)
    assert "went wrong" not in out and "⚠" not in out
    assert balanced(out)
    assert all(len(c) <= 4096 for c in bot.chunks(out))


def test_flags_match_api_counts():
    out = bot.handle_text("/flags 2026-11-30")
    assert "4 stockout" in out and "6 overstock" in out and "Showing 10 of 10" in out
    assert "Sunflower Oil 1L" in out and "₹1,10,140" in out


def test_filters_narrow_results():
    out = bot.handle_text("/flags 2026-11-30 critical")
    assert out.count("🔴") == 2 and "🔵" not in out


@pytest.mark.parametrize("cmd,needle", [("/flags bogus", "don't know the filter"), ("/flags 2030-01-01", "between"),
                                        ("/flags 2026-13-45", "YYYY-MM-DD"), ("/flags 2026-11-30 2026-11-29", "one date"),
                                        ("/transfers x", "only a date"), ("/pair D01", "Usage"),
                                        ("/pair D99 S004", "D99"), ("/nope", "Unknown command"), ("hello", "Send a command")])
def test_bad_input_gets_a_helpful_message(cmd, needle):
    out = bot.handle_text(cmd)
    assert needle in out and "went wrong" not in out


def test_user_text_is_escaped():
    assert "<script>" not in bot.handle_text("/flags <script>")


def test_markdown_becomes_telegram_html():
    h = bot.md_to_html("### Act today\n- **Mumbai:** out <now>")
    assert h == "<b>Act today</b>\n• <b>Mumbai:</b> out &lt;now&gt;"


def test_chunks_split_long_text_on_lines():
    text = "\n".join(["<b>x</b> " + "y" * 100] * 100)
    parts = bot.chunks(text)
    assert len(parts) > 1 and all(len(p) <= bot.MAX_LEN for p in parts) and balanced(text)
    assert "\n".join(parts) == text
    assert all(len(p) <= bot.MAX_LEN for p in bot.chunks("z" * 9000))


def test_pair_table_has_seven_days():
    out = bot.handle_text("/pair D01 S004 2026-11-30")
    assert len(re.findall(r"^2026-11-\d\d ", out, re.M)) == 7


def _record_tg(monkeypatch):
    calls = []

    def fake(client, method, **p):
        calls.append((method, p.get("text", "")))
        return {"ok": True, "result": {"message_id": 7}}
    monkeypatch.setattr(bot, "tg", fake)
    return calls


def test_slow_summary_shows_progress_then_replaces_it(monkeypatch):
    import time
    calls = _record_tg(monkeypatch)
    monkeypatch.setattr(bot, "PROGRESS_FIRST_S", 0.05)
    monkeypatch.setattr(bot, "PROGRESS_EVERY_S", 0.05)
    monkeypatch.setattr(bot, "handle_text", lambda t: (time.sleep(0.3), "DONE")[1])
    bot._process(None, {"message": {"chat": {"id": 1}, "text": "/summary"}})
    methods = [m for m, _ in calls]
    assert calls[1] == ("sendMessage", bot.PROGRESS[0])
    assert "editMessageText" in methods
    assert methods[-2:] == ["deleteMessage", "sendMessage"] and calls[-1][1] == "DONE"


def test_fast_summary_sends_no_progress(monkeypatch):
    calls = _record_tg(monkeypatch)
    monkeypatch.setattr(bot, "handle_text", lambda t: "DONE")
    bot._process(None, {"message": {"chat": {"id": 1}, "text": "/summary"}})
    assert [m for m, _ in calls] == ["sendChatAction", "sendMessage"]
