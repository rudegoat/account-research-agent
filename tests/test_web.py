"""The public demo page: sample results, a gated live run, and an HTML 404."""
import pytest
from fastapi.testclient import TestClient

from app import config
from app.main import create_app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("ENABLE_DOCS", raising=False)
    monkeypatch.delenv("ENABLE_WRITES", raising=False)
    return TestClient(create_app())


def _fake_research(domain):
    return {
        "domain": domain,
        "brief": "## Company snapshot\nOk",
        "trace": [{"n": 1, "tool": "crm_lookup", "input": {"domain": domain}, "summary": "existing"}],
        "tool_calls": 1,
    }


def test_home_page_states_the_demo_outcome(client):
    html = client.get("/").text
    assert "A company domain becomes a pre-call brief." in html
    assert "Try it live" in html
    assert "Watch walkthrough" in html
    assert "Sample results" in html
    assert "Run live" in html
    assert html.find('id="tab-live"') < html.find('id="tab-sample"')
    assert 'id="tab-live"' in html and 'aria-selected="true"' in html
    assert "How it works" in html
    assert "Built with" in html
    assert "30-60s" in html
    assert "Use your own keys" in html
    assert "Demo access key" in html
    assert "Remember on this device" in html
    assert 'inputmode="url"' in html
    assert 'type="url"' not in html
    assert 'value="linear.app"' in html
    assert "Real run on 2026-12-12" in html
    assert "Where your teams plan, build, and review software" in html
    assert "Founded in 2019" in html
    assert "Help us craft high-quality tools" in html
    assert "Account Executive, Enterprise" in html
    assert "Basic $10 per user/month" in html
    assert "prompt(" not in html
    assert 'href="mailto:surajsantlaniwork@gmail.com"' in html
    assert "https://platform.claude.com/keys/api-keys" in html
    assert "https://app.ai-ark.com/settings/api-management/dashboard" in html
    assert "not stored on the server" in html
    assert ">Locked<" in html
    assert "Unlocked" in html
    assert "Enter a company domain to research." in html
    assert "gtm_demo_key" in html
    assert "X-Webhook-Secret" in html
    assert "brightloop-example.io" in html
    assert "Maya Torres" in html
    assert "1. These figures" not in html
    assert "fictional" in html.lower()
    assert "brightloop.com" in html
    assert "would write:" in html
    for banned in ("Priya Shah", "Series B", "Austin", "stripe.com", "Trip summary"):
        assert banned not in html
    assert 'href="https://gtm-hub-bice.vercel.app"' in html
    assert 'href="https://github.com/rudegoat/account-research-agent"' in html
    assert 'href="https://in.linkedin.com/in/freelancersuraj"' in html
    assert 'href="https://github.com/rudegoat"' in html
    assert "Built by Suraj Santlani" in html
    assert 'id="walkthrough" hidden' in html
    assert 'preload="metadata"' in html
    assert "playsinline" in html
    assert 'poster="/walkthrough-poster.jpg"' in html
    assert "/walkthrough.mp4" in html
    empty_at = html.find("Enter a company domain to research.")
    fetch_at = html.find("fetch('/research'")
    assert 0 < empty_at < fetch_at


def test_page_does_not_echo_secrets(monkeypatch):
    monkeypatch.delenv("ENABLE_DOCS", raising=False)
    monkeypatch.setattr(config, "WEBHOOK_SECRET", "super-secret-value")
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "sk-ant-test-secret")
    html = TestClient(create_app()).get("/").text
    assert "super-secret-value" not in html
    assert "sk-ant-test-secret" not in html


def test_unknown_browser_route_is_html(client):
    res = client.get("/not-a-page", headers={"Accept": "text/html"})
    assert res.status_code == 404
    assert "text/html" in res.headers["content-type"]
    assert "Page not found" in res.text
    assert "Back to the demo" in res.text
    assert res.text.strip().startswith("<!doctype html>")
    assert 'href="https://gtm-hub-bice.vercel.app"' in res.text


def test_unknown_api_route_stays_json(client):
    res = client.get("/not-a-page", headers={"Accept": "application/json"})
    assert res.status_code == 404
    assert res.headers["content-type"].startswith("application/json")
    assert res.json() == {"detail": "Not Found"}

    curl = client.get("/not-a-page", headers={"Accept": "*/*"})
    assert curl.status_code == 404
    assert curl.json() == {"detail": "Not Found"}


def test_missing_walkthrough_is_not_a_page(client, monkeypatch, tmp_path):
    monkeypatch.setattr("app.main._VIDEO", tmp_path / "missing.mp4")
    monkeypatch.setattr("app.main._POSTER", tmp_path / "missing.jpg")
    res = client.get("/walkthrough.mp4")
    assert res.status_code == 404
    assert client.head("/walkthrough.mp4").status_code == 404
    assert client.get("/walkthrough-poster.jpg").status_code == 404


def test_shipped_walkthrough_is_served(client):
    video = client.get("/walkthrough.mp4")
    assert video.status_code == 200
    assert video.headers["content-type"].startswith("video/mp4")
    assert video.content[:8] == b"\x00\x00\x00\x18ftyp" or video.content[4:8] == b"ftyp"
    poster = client.get("/walkthrough-poster.jpg")
    assert poster.status_code == 200
    assert poster.headers["content-type"].startswith("image/jpeg")
    assert poster.content[:3] == b"\xff\xd8\xff"


def test_walkthrough_head_serves_a_real_file(client, monkeypatch, tmp_path):
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"\x00\x00\x00\x18ftypmp42")
    monkeypatch.setattr("app.main._VIDEO", video)
    res = client.head("/walkthrough.mp4")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("video/mp4")


def test_docs_hidden_unless_flag(monkeypatch):
    monkeypatch.delenv("ENABLE_DOCS", raising=False)
    hidden = TestClient(create_app())
    for path in ("/docs", "/redoc", "/openapi.json"):
        res = hidden.get(path, headers={"Accept": "application/json"})
        assert res.status_code == 404
        assert res.json() == {"detail": "Not Found"}

    monkeypatch.setenv("ENABLE_DOCS", "true")
    shown = TestClient(create_app())
    assert shown.get("/docs").status_code == 200
    assert "text/html" in shown.get("/docs").headers["content-type"]
    assert shown.get("/redoc").status_code == 200
    assert shown.get("/openapi.json").status_code == 200
    assert "openapi" in shown.get("/openapi.json").json()


def test_auth_and_domain_checks(client, monkeypatch):
    monkeypatch.setattr(config, "WEBHOOK_SECRET", "secret")
    rejected = client.post(
        "/research",
        json={"domain": "stripe.com"},
        headers={"X-Webhook-Secret": "nope"},
    )
    assert rejected.status_code == 401
    assert rejected.json() == {"detail": "invalid access key"}

    monkeypatch.setattr(config, "WEBHOOK_SECRET", "")
    missing = client.post("/research", json={"domain": ""})
    assert missing.status_code == 422
    assert missing.json() == {"detail": "Enter a company domain to research."}


def test_bad_key_does_not_consume_the_only_daily_slot(client, monkeypatch):
    monkeypatch.setattr(config, "WEBHOOK_SECRET", "secret")
    monkeypatch.setenv("DEMO_DAILY_CAP", "1")
    monkeypatch.setenv("DEMO_RATE_PER_HOUR", "5")
    rejected = client.post(
        "/research",
        json={"domain": "stripe.com"},
        headers={"X-Webhook-Secret": "nope"},
    )
    assert rejected.status_code == 401
    monkeypatch.setattr("app.main.research", _fake_research)
    allowed = client.post(
        "/research",
        json={"domain": "stripe.com"},
        headers={"X-Webhook-Secret": "secret"},
    )
    assert allowed.status_code == 200


def test_live_run_reports_suppressed_writes(client, monkeypatch):
    monkeypatch.setattr(config, "WEBHOOK_SECRET", "")
    monkeypatch.setattr("app.main.research", _fake_research)
    res = client.post("/research", json={"domain": "https://www.stripe.com/about"})
    assert res.status_code == 200
    body = res.json()
    assert body["domain"] == "stripe.com"
    assert body["writes"]["enabled"] is False
    assert any(item.startswith("would write:") for item in body["writes"]["actions"])
    assert "sk-" not in res.text
    joined = " ".join(body["writes"]["actions"]).lower()
    assert "hubspot" in joined and "slack" in joined and "email" in joined


def test_daily_cap_returns_a_friendly_429(client, monkeypatch):
    monkeypatch.setattr(config, "WEBHOOK_SECRET", "")
    monkeypatch.setenv("DEMO_DAILY_CAP", "1")
    monkeypatch.setenv("DEMO_RATE_PER_HOUR", "5")
    monkeypatch.setattr("app.main.research", _fake_research)
    assert client.post("/research", json={"domain": "stripe.com"}).status_code == 200
    limited = client.post("/research", json={"domain": "notion.so"})
    assert limited.status_code == 429
    assert "Sample results" in limited.json()["detail"]
    assert "Traceback" not in limited.text
    assert limited.headers["retry-after"]


def test_unsafe_domain_and_large_body_are_rejected(client, monkeypatch):
    monkeypatch.setattr(config, "WEBHOOK_SECRET", "")
    blocked = client.post("/research", json={"domain": "http://169.254.169.254/latest"})
    assert blocked.status_code == 422
    assert blocked.json()["detail"] == "Enter a public company domain, like linear.app."
    local = client.post("/research", json={"domain": "localhost"})
    assert local.status_code == 422
    assert "public company domain" in local.json()["detail"]
    huge = b'{"domain":"stripe.com","pad":"' + (b"a" * 5000) + b'"}'
    too_big = client.post("/research", content=huge, headers={"content-type": "application/json"})
    assert too_big.status_code == 413
    assert "too large" in too_big.json()["detail"]


def test_upstream_failure_hides_internals(client, monkeypatch):
    monkeypatch.setattr(config, "WEBHOOK_SECRET", "")

    def boom(_domain):
        raise RuntimeError("sk-ant-secret Traceback boom")

    monkeypatch.setattr("app.main.research", boom)
    res = client.post("/research", json={"domain": "stripe.com"})
    assert res.status_code == 502
    assert "sk-ant" not in res.text
    assert "Traceback" not in res.text
    assert "Nothing was written" in res.text
