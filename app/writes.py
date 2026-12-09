"""External side effects for a live demo run.

This agent researches. It does not create CRM records, post to Slack, or
send email. ENABLE_WRITES does not add those connectors. The flag only
changes the sentence we show, so a demo run cannot be talked into writing
by setting a header or a prompt.
"""
from app import config


def write_report(domain: str) -> dict:
    if not config.writes_enabled():
        return {
            "enabled": False,
            "actions": [
                f"would write: HubSpot create or update for {domain} (not called; CRM tool is search-only)",
                f"would write: Slack post about {domain} (not called; no Slack connector)",
                f"would write: email about {domain} (not called; no email connector)",
            ],
        }
    return {
        "enabled": True,
        "actions": [
            "ENABLE_WRITES is on, but this agent has no HubSpot create, Slack, or email connector. Nothing was sent.",
        ],
    }
