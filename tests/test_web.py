"""The public demo page: honest HTML for browsers, JSON for API clients."""
import pytest
from fastapi.testclient import TestClient

from app import config
from app.main import create_app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("ENABLE_DOCS", raising=False)
    return TestClient(create_app())


def test_home_page_states_the_demo_outcome(client):
    html = client.get("/").text
    assert "On demo data, a company domain becomes a ~450–500 word pre-call brief" in html
    assert "~30–60 s" in html
    assert "4–5 of 8 tool calls" in html
    assert "Live demo instance on demo data" in html
    assert "prompt(" not in html
    assert 'href="mailto:surajsantlaniwork@gmail.com"' in html
    assert "No key? Request access:" in html
    assert ">Locked<" in html
    assert "Unlocked" in html
    assert "Enter a company domain to research." in html
    assert "access key field above" in html
    empty_at = html.find("Enter a company domain to research.")
    fetch_at = html.find("fetch('/research'")
    assert 0 < empty_at < fetch_at


def test_unknown_browser_route_is_html(client):
    res = client.get("/not-a-page", headers={"Accept": "text/html"})
    assert res.status_code == 404
    assert "text/html" in res.headers["content-type"]
    assert "Page not found" in res.text
    assert "Back to the demo" in res.text
    assert res.text.strip().startswith("<!doctype html>")


def test_unknown_api_route_stays_json(client):
    res = client.get("/not-a-page", headers={"Accept": "application/json"})
    assert res.status_code == 404
    assert res.headers["content-type"].startswith("application/json")
    assert res.json() == {"detail": "Not Found"}

    curl = client.get("/not-a-page", headers={"Accept": "*/*"})
    assert curl.status_code == 404
    assert curl.json() == {"detail": "Not Found"}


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


def test_auth_and_domain_checks_unchanged(client, monkeypatch):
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
    assert missing.json() == {"detail": "valid domain required"}
