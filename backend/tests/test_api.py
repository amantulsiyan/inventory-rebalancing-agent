from fastapi.testclient import TestClient

from main import app

c = TestClient(app)


def test_flags_and_filters():
    r = c.get("/api/flags", params={"date": "2026-11-30"})
    assert r.status_code == 200
    body = r.json()
    assert body["pairs_evaluated"] == 160 and len(body["flags"]) > 0
    r2 = c.get("/api/flags", params={"date": "2026-11-30", "status": "STOCKOUT"}).json()
    assert r2["flags"] and all(f["status"] == "STOCKOUT" for f in r2["flags"])


def test_bad_dates():
    assert c.get("/api/flags", params={"date": "2026-12-05"}).status_code == 400
    assert c.get("/api/flags", params={"date": "nope"}).status_code == 400
    for loose in ("2026/11/30", "2026-11-30T23:00", "30-11-2026", "2026-02-30", "20261130"):
        assert c.get("/api/flags", params={"date": loose}).status_code == 400, loose


def test_summary_always_returns_text(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    r = c.get("/api/summary", params={"date": "2026-11-29", "refresh": True}).json()
    assert r["summary"] and r["source"] in ("template", "gemini")


def test_other_endpoints():
    assert c.get("/api/transfers", params={"date": "2026-11-30"}).json()["transfers"]
    assert c.get("/api/dq-report").json()["issues"]
    assert c.get("/api/pair", params={"date": "2026-11-30", "depot_id": "D01", "sku_id": "S004"}).status_code == 200
    assert c.get("/api/meta").json()["max_date"] == "2026-11-30"
    # pair with no projected stockout day (NaN) must still serialise
    r = c.get("/api/pair", params={"date": "2026-11-30", "depot_id": "D01", "sku_id": "S009"})
    assert r.status_code == 200 and r.json()["metrics"]["days_to_stockout"] is None


def test_grounding_check():
    from agent.agent import grounding_check
    assert grounding_check("Mumbai has 1068 units overdue", [{"x": 1068}]) == []
    assert grounding_check("Mumbai has 9999 units", [{"x": 1068}]) == ["9999"]
    assert grounding_check("There are 17 affected depots", [{"x": 6}]) == ["17"]


def test_summary_cache_fingerprint_tracks_model_chain(monkeypatch):
    import agent.agent as ag

    brief = {"date": "2026-11-30", "flags": []}
    before = ag._fingerprint(brief)
    monkeypatch.setattr(ag.C, "GEMINI_MODEL", "different-model")
    assert ag._fingerprint(brief) != before


def test_summary_text_cleanup():
    from agent.agent import clean_text
    brief = {"flags": [{"next_po": {"days_until_due": -4}, "impact_inr": 1}]}
    text, leaked = clean_text("PO000135 is 4 days overdue (days_until_due: -4). See impact_inr.", brief)
    assert "days_until_due" not in text
    assert leaked == ["impact_inr"]


def test_all_pairs_endpoint():
    from fastapi.testclient import TestClient
    from main import app
    r = TestClient(app).get("/api/pairs", params={"date": "2026-11-30"}).json()
    assert len(r["pairs"]) == 160
    assert sum(p["status"] == "OK" for p in r["pairs"]) == 150


def test_failed_regenerate_keeps_saved_summary(monkeypatch, tmp_path):
    import json
    from google import genai
    import agent.agent as ag

    monkeypatch.setattr(ag, "CACHE_DIR", tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "")
    fp = c.get("/api/summary", params={"date": "2026-11-28"}).json()["fingerprint"]
    saved = {"date": "2026-11-28", "source": "gemini", "model": "m", "summary": "saved text", "fingerprint": fp}
    (tmp_path / "2026-11-28.json").write_text(json.dumps(saved), encoding="utf-8")

    def boom(*a, **k):
        raise RuntimeError("quota")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(genai, "Client", boom)
    r = c.get("/api/summary", params={"date": "2026-11-28", "refresh": True}).json()
    assert r["summary"] == "saved text" and "quota" in r["refresh_error"]


def test_empty_date_is_a_400():
    for path in ("/api/flags", "/api/pairs", "/api/transfers", "/api/summary"):
        assert c.get(path, params={"date": ""}).status_code == 400
