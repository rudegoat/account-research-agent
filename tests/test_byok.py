"""Bring-your-own-key runs use the visitor's keys and a looser cap."""
import logging

import httpx
import pytest
from fastapi.testclient import TestClient

from app import config, credentials
from app.agent import AnthropicModel
from app.main import create_app
from app.tools import crm_lookup, enrich_company


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("ENABLE_DOCS", raising=False)
    monkeypatch.delenv("ENABLE_WRITES", raising=False)
    return TestClient(create_app())


VISITOR = "sk-ant-visitor-key-0123456789"
VISITOR_AIARK = "visitor-aiark-key-0123456789"
OWNER = "sk-ant-owner-secret-value"


def _fake_research(domain):
    logging.getLogger("app.byoktest").info("model key %s", credentials.anthropic_key())
    return {
        "domain": domain,
        "brief": "## Company snapshot\nOk",
        "trace": [{"n": 1, "tool": "crm_lookup", "input": {"domain": domain}, "summary": "net-new"}],
        "tool_calls": 1,
    }


def test_own_key_replaces_owner_keys_and_is_not_logged(client, monkeypatch, caplog):
    monkeypatch.setattr(config, "WEBHOOK_SECRET", "secret")
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", OWNER)
    monkeypatch.setattr(config, "AIARK_API_KEY", "owner-aiark-secret")
    monkeypatch.setattr(config, "HUBSPOT_TOKEN", "owner-hubspot-secret")
    seen = {}

    def spy(domain):
        seen["anthropic"] = credentials.anthropic_key()
        seen["aiark"] = credentials.aiark_key()
        seen["hubspot"] = credentials.hubspot_token()
        seen["byok"] = credentials.is_byok()
        return _fake_research(domain)

    monkeypatch.setattr("app.main.research", spy)
    with caplog.at_level(logging.INFO):
        res = client.post(
            "/research",
            json={"domain": "www.contenttorque.com", "keys": {"anthropic": VISITOR, "aiark": VISITOR_AIARK}},
            headers={"X-Webhook-Secret": "wrong"},
        )
    assert res.status_code == 200
    assert res.json()["domain"] == "contenttorque.com"
    assert seen == {
        "anthropic": VISITOR,
        "aiark": VISITOR_AIARK,
        "hubspot": "",
        "byok": True,
    }
    assert VISITOR not in res.text
    assert VISITOR_AIARK not in res.text
    assert VISITOR not in caplog.text
    assert VISITOR_AIARK not in caplog.text
    assert OWNER not in res.text


def test_bare_domain_and_full_url_normalize(client, monkeypatch):
    monkeypatch.setattr(config, "WEBHOOK_SECRET", "secret")
    monkeypatch.setattr("app.main.research", _fake_research)
    bare = client.post(
        "/research",
        json={"domain": "contenttorque.com", "keys": {"anthropic": VISITOR}},
    )
    assert bare.status_code == 200
    assert bare.json()["domain"] == "contenttorque.com"
    full = client.post(
        "/research",
        json={"domain": "https://www.Linear.app/about", "keys": {"anthropic": VISITOR}},
    )
    assert full.status_code == 200
    assert full.json()["domain"] == "linear.app"


def test_bad_visitor_key_is_not_echoed(client, monkeypatch):
    monkeypatch.setattr(config, "WEBHOOK_SECRET", "secret")
    res = client.post(
        "/research",
        json={"domain": "linear.app", "keys": {"anthropic": "not a key ZZZUNIQUEKEY"}},
    )
    assert res.status_code == 422
    assert "ZZZUNIQUEKEY" not in res.text
    assert "does not look valid" in res.json()["detail"]


def test_own_key_cap_does_not_spend_the_owner_daily_cap(client, monkeypatch):
    monkeypatch.setattr(config, "WEBHOOK_SECRET", "secret")
    monkeypatch.setattr("app.main.research", _fake_research)
    monkeypatch.setenv("DEMO_DAILY_CAP", "1")
    monkeypatch.setenv("DEMO_RATE_PER_HOUR", "5")
    monkeypatch.setenv("DEMO_BYOK_RATE_PER_HOUR", "2")
    owner = client.post(
        "/research",
        json={"domain": "linear.app"},
        headers={"X-Webhook-Secret": "secret"},
    )
    assert owner.status_code == 200
    blocked = client.post(
        "/research",
        json={"domain": "notion.so"},
        headers={"X-Webhook-Secret": "secret"},
    )
    assert blocked.status_code == 429
    first = client.post("/research", json={"domain": "linear.app", "keys": {"anthropic": VISITOR}})
    second = client.post("/research", json={"domain": "www.linear.app", "keys": {"anthropic": VISITOR}})
    third = client.post("/research", json={"domain": "linear.app/pricing", "keys": {"anthropic": VISITOR}})
    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json()["domain"] == "linear.app"
    assert third.status_code == 429
    assert "own-key" in third.json()["detail"]


def test_byok_model_header_is_the_visitor_key(monkeypatch):
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", OWNER)
    monkeypatch.setenv("DEMO_MAX_TOKENS", "90000")
    captured = {}

    class Resp:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"content": [{"type": "text", "text": "ok"}]}

    def fake_post(url, headers=None, json=None, timeout=None):
        captured["key"] = headers["x-api-key"]
        captured["max_tokens"] = json["max_tokens"]
        return Resp()

    monkeypatch.setattr("app.agent.httpx.post", fake_post)
    token = credentials.use(credentials.RequestCredentials(VISITOR, "", "", True))
    try:
        AnthropicModel().create([{"role": "user", "content": "hi"}], "sys")
    finally:
        credentials.reset(token)
    assert captured["key"] == VISITOR
    assert captured["max_tokens"] == 2000


def test_byok_crm_does_not_call_hubspot(monkeypatch):
    monkeypatch.setattr(config, "MOCK", False)
    monkeypatch.setattr(config, "HUBSPOT_TOKEN", "owner-hubspot-secret")

    def explode(*_args, **_kwargs):
        raise AssertionError("network")

    monkeypatch.setattr(httpx, "Client", explode)
    token = credentials.use(credentials.RequestCredentials(VISITOR, "", "", True))
    try:
        result = crm_lookup("linear.app")
    finally:
        credentials.reset(token)
    assert result["net_new"] is True
    assert "not queried" in result["note"].lower()
    assert "owner-hubspot-secret" not in str(result)


def test_byok_enrich_does_not_use_the_owner_aiark_key(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "MOCK", False)
    monkeypatch.setattr(config, "AIARK_API_KEY", "owner-aiark-secret")
    monkeypatch.setattr(config, "STATE_DIR", tmp_path)
    posts = []

    def explode(*_args, **_kwargs):
        posts.append(True)
        raise AssertionError("aiark")

    monkeypatch.setattr(httpx, "post", explode)
    monkeypatch.setattr(
        "app.tools.fetch_public_info",
        lambda domain, path="": {"url": "https://linear.app", "text": "Where your teams plan, build, and review software"},
    )
    token = credentials.use(credentials.RequestCredentials(VISITOR, "", "", True))
    try:
        result = enrich_company("linear.app")
    finally:
        credentials.reset(token)
    assert posts == []
    assert result["source"] == "domain_scrape"
    assert "Where your teams plan" in result["description"]
