"""Bounds on domains, tokens, and HubSpot calls."""
import json
from pathlib import Path

import httpx
import pytest

from app import config
from app.agent import AnthropicModel
from app.safety import clean_path, clean_user_key, normalize_domain, redirect_allowed
from app.tools import crm_lookup, fetch_public_info


def test_domain_and_path_bounds():
    assert normalize_domain("https://www.Stripe.com/about") == "stripe.com"
    assert normalize_domain("brightloop-example.io") == "brightloop-example.io"
    assert normalize_domain("www.contenttorque.com") == "contenttorque.com"
    assert normalize_domain("contenttorque.com") == "contenttorque.com"
    assert normalize_domain("https://www.contenttorque.com/pricing?q=1") == "contenttorque.com"
    assert normalize_domain("HTTP://WWW.Linear.app/about") == "linear.app"
    for bad in ("", "localhost", "127.0.0.1", "169.254.169.254", "evil.local",
                "http://169.254.169.254/latest", "user@acme.com", "acme.com:443", "not a domain"):
        assert normalize_domain(bad) is None
    assert clean_path("") == ""
    assert clean_path("about") == "/about"
    assert clean_path("/../../etc/passwd") is None
    assert clean_path("https://evil.test/") is None
    assert redirect_allowed("https://stripe.com/pricing") is True
    assert redirect_allowed("http://127.0.0.1/") is False
    assert redirect_allowed("http://metadata.google.internal/") is False
    assert clean_user_key(None) == ""
    assert clean_user_key("   ") == ""
    assert clean_user_key("sk-ant-visitor-key") == "sk-ant-visitor-key"
    assert clean_user_key("has spaces") is None
    assert clean_user_key("short") is None
    assert clean_user_key("x" * 201) is None


def test_max_tokens_are_capped(monkeypatch):
    monkeypatch.setenv("DEMO_MAX_TOKENS", "99999")
    assert config.max_output_tokens() == 2000
    monkeypatch.setenv("DEMO_MAX_TOKENS", "nope")
    assert config.max_output_tokens() == 1200
    monkeypatch.setenv("DEMO_MAX_TOKENS", "100")
    assert config.max_output_tokens() == 256


def test_model_call_caps_tokens_and_keeps_the_key_out_of_the_body(monkeypatch):
    monkeypatch.setenv("DEMO_MAX_TOKENS", "90000")
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "sk-ant-test-secret")
    captured = {}

    class Resp:
        def raise_for_status(self):
            return None

        def json(self):
            return {"content": [{"type": "text", "text": "ok"}]}

    def fake_post(url, headers=None, json=None, timeout=None):
        captured["headers"] = headers
        captured["body"] = json
        return Resp()

    monkeypatch.setattr("app.agent.httpx.post", fake_post)
    result = AnthropicModel().create([{"role": "user", "content": "hi"}], "sys")
    assert captured["body"]["max_tokens"] == 2000
    assert captured["headers"]["x-api-key"] == "sk-ant-test-secret"
    assert "sk-ant-test-secret" not in json.dumps(result)


def test_live_tools_reject_bad_targets_without_network(monkeypatch):
    monkeypatch.setattr(config, "MOCK", False)

    def explode(*_args, **_kwargs):
        raise AssertionError("network")

    monkeypatch.setattr(httpx, "Client", explode)
    monkeypatch.setattr(httpx, "post", explode)
    assert crm_lookup("169.254.169.254")["error"] == "domain not allowed"
    assert fetch_public_info("acme.com", "/../../etc/passwd")["error"] == "path not allowed"


def test_deals_come_from_associations(monkeypatch):
    monkeypatch.setattr(config, "MOCK", False)
    calls = []

    class Resp:
        def __init__(self, code, payload):
            self.status_code = code
            self._payload = payload

        def json(self):
            return self._payload

    class Client:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json=None):
            calls.append(("POST", url))
            if url.endswith("/companies/search"):
                return Resp(200, {"results": [{
                    "id": "42",
                    "properties": {"name": "Acme", "industry": "X", "numberofemployees": "10", "icp_score": "1"},
                }]})
            if url.endswith("/contacts/search"):
                return Resp(200, {"results": []})
            if url.endswith("/deals/batch/read"):
                return Resp(200, {"results": [{"properties": {
                    "dealname": "Acme expansion", "dealstage": "appointmentscheduled", "amount": "1000",
                }}]})
            raise AssertionError(url)

        def get(self, url, params=None):
            calls.append(("GET", url))
            assert url == "/crm/v4/objects/companies/42/associations/deals"
            return Resp(200, {"results": [{"toObjectId": 99}]})

    monkeypatch.setattr("app.tools.httpx.Client", Client)
    out = crm_lookup("acme.com")
    assert out["deals"][0]["dealname"] == "Acme expansion"
    assert out["net_new"] is False
    assert not any(path.endswith("/deals/search") for _method, path in calls)


def test_hubspot_write_paths_are_absent():
    src = Path("app/tools.py").read_text(encoding="utf-8")
    for banned in ("batch/create", "slack.com", "api.slack.com", "objects/notes", "/deals/search"):
        assert banned not in src
    assert "/crm/v3/objects/deals/batch/read" in src


def test_system_prompt_forbids_invented_facts():
    from app.agent import research

    class Capture:
        def __init__(self):
            self.system = ""

        def create(self, messages, system):
            self.system = system
            return {"content": [{"type": "text", "text": "brief"}]}

    monkey = pytest.MonkeyPatch()
    monkey.setattr(config, "MOCK", True)
    model = Capture()
    research("brightloop-example.io", model=model)
    monkey.undo()
    assert "fictional" in model.system
    assert "Never add funding" in model.system
    assert "under 450" in model.system
