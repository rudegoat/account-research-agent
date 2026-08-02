"""The loop is the product -- test it with a scripted fake model."""
import pytest

from app import config
from app.agent import research
from app.tools import crm_lookup, enrich_company


@pytest.fixture(autouse=True)
def mock_mode(monkeypatch):
    monkeypatch.setattr(config, "MOCK", True)


def _tool_use(name, args, use_id="t1"):
    return {"content": [{"type": "tool_use", "id": use_id, "name": name,
                         "input": args}]}


def _final(text):
    return {"content": [{"type": "text", "text": text}]}


class ScriptedModel:
    def __init__(self, script):
        self.script = list(script)
        self.received = []

    def create(self, messages, system):
        self.received.append(messages)
        return self.script.pop(0)


def test_agent_runs_tools_then_writes_brief():
    model = ScriptedModel([
        _tool_use("crm_lookup", {"domain": "brightloop-example.io"}),
        _tool_use("enrich_company", {"domain": "brightloop-example.io"}, "t2"),
        _final("## Company snapshot\nBrightLoop brief."),
    ])
    result = research("brightloop-example.io", model=model)
    assert result["tool_calls"] == 2
    assert [t["tool"] for t in result["trace"]] == ["crm_lookup", "enrich_company"]
    assert "BrightLoop brief" in result["brief"]
    # tool results were fed back to the model as tool_result blocks
    followup = model.received[1]
    assert followup[-1]["content"][0]["type"] == "tool_result"


def test_tool_budget_is_enforced():
    script = [_tool_use("fetch_public_info",
                        {"domain": "x.com", "path": ""}, f"t{i}")
              for i in range(12)] + [_final("brief")]
    model = ScriptedModel(script)
    result = research("x.com", model=model)
    assert result["tool_calls"] <= config.MAX_TOOL_CALLS


def test_tool_error_returns_to_model_not_crash():
    model = ScriptedModel([
        _tool_use("crm_lookup", {"wrong_arg": "x"}),   # bad args -> TypeError
        _final("brief despite tool error"),
    ])
    result = research("x.com", model=model)
    assert "error" in result["trace"][0]["summary"].lower()
    assert result["brief"]


def test_tools_mock_fixtures():
    crm = crm_lookup("brightloop-example.io")
    assert crm["net_new"] is False and crm["contacts"][0]["firstname"] == "Maya"
    assert crm_lookup("unknown.com")["net_new"] is True
    assert enrich_company("brightloop-example.io")["industry"] == "SaaS"
