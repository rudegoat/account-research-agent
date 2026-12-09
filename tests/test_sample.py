"""Sample brief: fixture-grounded, short, and labeled as fiction."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_sample_brief_is_grounded_and_under_the_cap():
    sample = json.loads((ROOT / "fixtures" / "sample_run.json").read_text(encoding="utf-8"))
    brief = sample["brief"]
    blob = (ROOT / "config" / "offering.md").read_text(encoding="utf-8")
    for name in ("crm_lookup.json", "enrich_company.json", "public_info.json"):
        blob += (ROOT / "fixtures" / name).read_text(encoding="utf-8")
    stripped = re.sub(r"(?m)^\d+\.\s+", "", brief)
    for number in set(re.findall(r"\d+", stripped)):
        assert number in blob, number
    words = re.findall(r"[A-Za-z0-9]+(?:'[A-Za-z]+)?", brief)
    assert len(words) < 450
    lowered = brief.lower()
    for banned in ("stripe", "collison", "billion", "surveymonkey", "series c", "san francisco"):
        assert banned not in lowered
    assert "fictional" in lowered
    assert "Maya Torres" in brief
    assert "Priya Shah" in brief
    assert "COMPUTER_SOFTWARE" in brief
    assert "SaaS" in brief
    assert sample["tool_calls"] == len(sample["trace"]) == 4
    assert sample["domain"] == "brightloop-example.io"


def test_sample_sections_match_the_prompt():
    brief = json.loads((ROOT / "fixtures" / "sample_run.json").read_text(encoding="utf-8"))["brief"]
    headings = re.findall(r"^## .+$", brief, flags=re.M)
    assert headings == [
        "## Company snapshot",
        "## What our CRM knows",
        "## Positioning & momentum",
        "## Likely pains → our angle",
        "## Suggested talk track",
        "## Three discovery questions",
    ]
