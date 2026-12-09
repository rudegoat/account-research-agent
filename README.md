# account-research-agent

[![ci](https://github.com/rudegoat/account-research-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/rudegoat/account-research-agent/actions/workflows/ci.yml)

A raw Anthropic tool-use loop — no frameworks — that researches a company and writes an AE-ready pre-call brief: CRM history, firmographics, public positioning, pain hypotheses mapped to the offering, talk track, discovery questions.

> 🌐 **Live demo instance on demo data:** [account-research-agent-smoky.vercel.app](https://account-research-agent-smoky.vercel.app) — real APIs, demo records · 🎥 **Demo video:** _Loom coming soon_

## The problem

Reps spend about 20 minutes researching before every call. CRM history, firmographics, and the company site sit in different tabs, and the notes rarely become a brief the next person can use.

This agent does that research and writes the pre-call brief: snapshot, CRM history, pains mapped to the offering, a talk track, and discovery questions.

```bash
python -m app.agent stripe.com     # brief prints in ~30-60s with a live tool trace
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
- **Credit-aware:** enrichment results cache by domain; repeat research on the same account costs zero vendor credits.
- **The loop is tested with a scripted fake model** — tool budget enforcement, result feedback, and error handling run in CI with no API keys.
- **Offering-aware, config-driven:** pain-mapping reads [config/offering.md](config/offering.md); swap it and the agent researches for your product.
- **Output is written to be read by a human, not a parser.** Model output is normalised to plain ASCII punctuation — em dashes and smart quotes are a tell of machine-written text and break CSV exports — and the brief renders as real headings and lists rather than raw markdown.

## Observed metrics

From the live demo instance on demo data:

| Metric | Value |
|---|---|
| Brief length | ~450–500 words across six fixed sections |
| Tool calls per run | 4–5 of a hard 8-call budget, chosen by the model |
| End-to-end latency | ~30–60 s |
| CRM privilege | read-only service key — the agent cannot write, by design |
| Enrichment cost on repeat research | 0 — results cache by domain |
| Loop coverage in CI | tool budget, result feedback and tool-error handling all tested with a scripted fake model, no API keys |

## Quickstart (mock mode — zero keys)

```bash
pip install -r requirements.txt
pytest -q
MOCK=true python -m app.agent brightloop-example.io   # fixture-backed run
```

## Real mode

`cp .env.example .env`, add keys, then the CLI above or `python -m app.main` for the gated web demo (input a domain, watch the tool trace, read the brief). The public site is a live demo instance on demo data: the tools call real APIs, and the records are demo data.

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
