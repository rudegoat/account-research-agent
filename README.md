# account-research-agent

[![ci](https://github.com/rudegoat/account-research-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/rudegoat/account-research-agent/actions/workflows/ci.yml)

A raw Anthropic tool-use loop — no frameworks — that researches a company and writes an AE-ready pre-call brief: CRM history, firmographics, public positioning, pain hypotheses mapped to the offering, talk track, discovery questions.

> **Live demo instance on demo data:** [account-research-agent-smoky.vercel.app](https://account-research-agent-smoky.vercel.app). Sample public pages are a real fetch of linear.app on 2026-12-12. The CRM contact is synthetic. A live run calls the real APIs with either the demo key or your own Anthropic key.
>
> **Walkthrough:** commit `public/walkthrough.mp4` (optional poster: `public/walkthrough-poster.jpg`). The page serves it at `/walkthrough.mp4` and hides the section until that file exists.

## The problem

CRM history, firmographics, and the company site sit in different tabs, and the notes rarely become a brief the next person can use.

This agent does that research and writes the pre-call brief: snapshot, CRM history, pains mapped to the offering, a talk track, and discovery questions.

```bash
python -m app.agent linear.app     # brief prints after the tool loop, with a live tool trace
```

## Design

```mermaid
flowchart TD
    U["Company domain"] --> LOOP{"Agent loop<br/>the model picks the next tool"}

    LOOP -->|tool_use| T1["crm_lookup<br/>read-only CRM key"]
    LOOP -->|tool_use| T2["enrich_company<br/>cached by domain"]
    LOOP -->|tool_use| T3["fetch_public_info<br/>home, about, careers, pricing"]

    T1 & T2 & T3 --> RESULT["Result returned to the model<br/>tool errors included, never raised"]
    RESULT --> BUDGET{"8 tool calls used?"}
    BUDGET -->|no| LOOP
    BUDGET -->|yes| WRITE

    LOOP -->|"no more tools needed"| WRITE["Pre-call brief<br/>snapshot, CRM history,<br/>pains mapped to the offering,<br/>talk track, discovery questions"]
```

- **~200 lines of loop, zero frameworks** ([app/agent.py](app/agent.py)). The Messages API tool-use cycle, a call budget, a trace, and error piping (tool exceptions go back to the model as results, not crashes). Small enough to read in one sitting — that's the point.
- **Least-privilege by construction:** the CRM tool uses a deliberately read-only HubSpot service key. A research agent that *can't* write is a security decision, not an accident.
- **Credit-aware:** enrichment results cache by domain, so a repeat on the same machine costs zero vendor credits. Serverless instances do not share that file.
- **The loop is tested with a scripted fake model** — tool budget enforcement, result feedback, and error handling run in CI with no API keys.
- **Offering-aware, config-driven:** pain-mapping reads [config/offering.md](config/offering.md); swap it and the agent researches for your product.
- **Output is written to be read by a human, not a parser.** Model output is normalised to plain ASCII punctuation — em dashes and smart quotes are a tell of machine-written text and break CSV exports — and the brief renders as real headings and lists rather than raw markdown.

## Observed metrics

Latency below is a documented demo observation, not a new timing run. The other rows are enforced in code or counted from the saved sample.

| Metric | Value |
|---|---|
| Brief length | Under 450 words, six fixed sections (the prompt cap) |
| Tool-call budget | 8, hard stop in the loop. Documented demo runs use 4-5 calls. The saved sample uses 4 |
| End-to-end latency | 30-60 s, the documented demo observation. No timing log is committed, and this was not remeasured |
| CRM privilege | Read-only. Search, plus deals loaded from the company's associations. The agent cannot create or update records |
| Enrichment cost on a cache hit | 0 vendor credits. The cache is a local file, so hosted instances do not share it |
| External writes | Off. No HubSpot create, Slack post, or email. A result says what it would have written |
| Live demo caps | Demo key: 5 runs per IP per hour, 40 runs per day across everyone. Own keys: 20 runs per IP per hour, and they do not spend the daily cap. Upstash Redis when configured, otherwise in-memory per instance |
| Loop coverage in CI | tool budget, result feedback and tool-error handling all tested with a scripted fake model, no API keys |

## Quickstart (mock mode — zero keys)

```bash
pip install -r requirements.txt
pytest -q
MOCK=true python -m app.agent brightloop-example.io   # fixture-backed run
```

## Real mode

`cp .env.example .env`, add keys, then the CLI above or `python -m app.main` for the web demo. The public site is a live demo instance on demo data. Sample public pages are the committed fetch of linear.app on 2026-12-12. The CRM contact stays on the fictional domain brightloop-example.io, because private CRM records are not public. Run live calls the real APIs.

A visitor can use their own Anthropic key, and an optional AI Ark key for enrichment. Those keys are used for that request only, are not stored or logged, and are capped at `DEMO_BYOK_RATE_PER_HOUR` (default 20 per IP). Without an AI Ark key, enrichment falls back to the public homepage. A bring-your-own-key run does not query the demo HubSpot workspace. The demo access key still uses the owner's keys, at `DEMO_RATE_PER_HOUR` (default 5 per IP) and `DEMO_DAILY_CAP` (default 40 per day for every visitor).

Set `UPSTASH_REDIS_REST_URL` and `UPSTASH_REDIS_REST_TOKEN` to share those counters across serverless instances. Without them, each instance counts in memory. `DEMO_MAX_TOKENS` caps model output (default 1200, never above 2000). `ENABLE_WRITES` stays unset: this agent has no write connector, and the result says `would write:` for HubSpot, Slack, and email.

## Tools and APIs used

| Layer | What |
|---|---|
| LLM | Anthropic Claude API (Messages) with **tool use** — the raw loop, no agent framework |
| Agent tools | `crm_lookup` (HubSpot, read-only key), `enrich_company` (AI-Ark, cached by domain), `fetch_public_info` (direct HTTP) |
| CRM | HubSpot CRM API v3 — search only, by design |
| Config | Markdown offering document that drives pain-mapping |
| Key libraries | httpx, python-dotenv |
| Language / runtime | Python 3.11+, FastAPI, Uvicorn |
| Hosting | Vercel serverless functions |
| CI | GitHub Actions (tests on push, scheduled health check of the live demo) |
| Testing | pytest — full suite runs offline with no API keys |

Deliberately no LangChain, LlamaIndex or similar. The loop is about 200 lines
and readable in one sitting, which is the point.

## License

MIT
