"""Raw Anthropic tool-use loop. No frameworks -- the loop IS the product.

The model decides which tools to call and in what order (capped at
MAX_TOOL_CALLS); every call is traced. The final message is the pre-call
brief in Markdown.
"""
import json
import logging
import re

import httpx

from app import config, credentials
from app.safety import bound_args, redact, safe_error
from app.tools import REGISTRY, TOOL_DEFS

log = logging.getLogger(__name__)


class ProviderRejected(Exception):
    """The model rejected the API key. The argument is a provider name, never the key."""

SYSTEM = """You are a sales research analyst at Vantage (a fictional
sales-engagement platform). Produce a pre-call brief for an AE about the
company at the given domain.

Our offering, for pain-mapping:
<offering>
{offering}
</offering>

Process: use your tools. Always check the CRM first (existing relationship
changes everything). Then firmographics, then public pages for positioning
and momentum. Stop researching when you have enough — don't burn calls.

Formatting rules:
- Put every list item on its own line. Numbered lists use "1. ", "2. ", "3. "
  each starting a new line; bullets use "- ".
- Use plain hyphens only. Never use em dashes or en dashes.
- No emoji.

Then write the brief in Markdown with exactly these sections:
## Company snapshot
## What our CRM knows  (or "Net-new account" if nothing)
## Positioning & momentum
## Likely pains → our angle   (map THEIR situation to OUR offering, specific)
## Suggested talk track
## Three discovery questions

Ground every claim in tool results. If a tool result says the company is
fictional or sample data, say that in the snapshot. Never add funding,
headcount, hiring, stack, or people who are not in the tool results. If
data was unavailable, say so rather than inventing. Keep it under 450
words -- an AE reads this in 2 minutes."""


class AnthropicModel:
    def create(self, messages: list[dict], system: str) -> dict:
        resp = httpx.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": credentials.anthropic_key(),
                     "anthropic-version": "2023-06-01",
                     "content-type": "application/json"},
            json={"model": config.MODEL, "max_tokens": config.max_output_tokens(),
                  "system": system, "tools": TOOL_DEFS, "messages": messages},
            timeout=120)
        if getattr(resp, "status_code", 200) in (401, 403):
            raise ProviderRejected("anthropic")
        resp.raise_for_status()
        return resp.json()


def plain_punctuation(text: str) -> str:
    """Normalise typographic punctuation to plain ASCII.

    Em and en dashes are a well-known tell of machine-written text, and smart
    quotes render badly in CRM fields and CSV exports. The prompt asks the
    model to avoid them; this guarantees it.
    """
    for fancy, plain in [("—", " - "), ("–", "-"), ("−", "-"),
                         ("‘", "'"), ("’", "'"),
                         ("“", '"'), ("”", '"'), ("…", "...")]:
        text = text.replace(fancy, plain)
    return re.sub(r"  +", " ", text)


def research(domain: str, model=None) -> dict:
    model = model or AnthropicModel()
    offering = (config.CONFIG_DIR / "offering.md").read_text(encoding="utf-8")[:8000]
    system = SYSTEM.format(offering=offering)
    messages = [{"role": "user",
                 "content": f"Research {domain} and write the pre-call brief."}]
    trace, tool_calls = [], 0

    while True:
        response = model.create(messages, system)
        tool_uses = [b for b in response["content"] if b["type"] == "tool_use"]
        if not tool_uses or tool_calls >= config.MAX_TOOL_CALLS:
            text = "".join(b.get("text", "") for b in response["content"]
                           if b["type"] == "text")
            return {"domain": domain, "brief": plain_punctuation(text)[:8000],
                    "trace": trace, "tool_calls": tool_calls}

        messages.append({"role": "assistant", "content": response["content"]})
        results = []
        for use in tool_uses:
            tool_calls += 1
            name, args = use["name"], bound_args(use.get("input"))
            log.info("tool %d: %s", tool_calls, name)
            try:
                output = REGISTRY[name](**args)
            except Exception as exc:  # noqa: BLE001 -- tool errors go back to the model
                output = safe_error(exc)
            trace.append({"n": tool_calls, "tool": name, "input": args,
                          "summary": redact(str(output))})
            if tool_calls >= config.MAX_TOOL_CALLS:
                output = {**output, "_note": "tool budget exhausted; write the brief now"}
            results.append({"type": "tool_result", "tool_use_id": use["id"],
                            "content": json.dumps(output)[:6000]})
        messages.append({"role": "user", "content": results})


if __name__ == "__main__":
    import argparse, sys
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser()
    parser.add_argument("domain")
    args = parser.parse_args()
    result = research(args.domain)
    print("\n" + "=" * 60)
    print(result["brief"])
    print("=" * 60)
    print(f"({result['tool_calls']} tool calls)", file=sys.stderr)
