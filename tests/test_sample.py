"""Sample page facts come from the dated public fetch, not from invented copy."""
import json
from pathlib import Path

from app.present import _EXCERPTS, careers_roles

ROOT = Path(__file__).resolve().parents[1]


def _run() -> dict:
    return json.loads((ROOT / "fixtures" / "real_public_run.json").read_text(encoding="utf-8"))


def test_real_public_run_is_dated_and_quoted():
    run = _run()
    assert run["label"] == "Real run on 2026-12-12"
    assert run["fetched_at"] == "2026-12-12"
    assert run["domain"] == "linear.app"
    assert run["tool"] == "fetch_public_info"
    pages = {page["path"]: page["text"] for page in run["pages"]}
    assert pages[""] and pages["/about"] and pages["/careers"] and pages["/pricing"]
    for path, _label, needle in _EXCERPTS:
        assert needle in pages[path], needle
    roles = careers_roles(pages["/careers"])
    assert len(roles) >= 15
    for role in roles:
        assert role["title"] in pages["/careers"]
        assert role["location"] in pages["/careers"]
        assert role["title"] != role["location"]


def test_synthetic_crm_is_not_the_real_company():
    crm = json.loads((ROOT / "fixtures" / "crm_lookup.json").read_text(encoding="utf-8"))
    row = crm["brightloop-example.io"]
    blob = json.dumps(row)
    assert "linear.app" not in blob
    assert row["contacts"][0]["email"].endswith("@brightloop-example.io")
    enrich = json.loads((ROOT / "fixtures" / "enrich_company.json").read_text(encoding="utf-8"))
    assert "fictional" in enrich["brightloop-example.io"]["description"].lower()
