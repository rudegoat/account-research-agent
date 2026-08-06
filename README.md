# account-research-agent

[![ci](https://github.com/rudegoat/account-research-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/rudegoat/account-research-agent/actions/workflows/ci.yml)

A raw Anthropic tool-use loop — no frameworks — that researches a company and writes an AE-ready pre-call brief: CRM history, firmographics, public positioning, pain hypotheses mapped to the offering, talk track, discovery questions.

> 🌐 **Live demo:** [account-research-agent-smoky.vercel.app](https://account-research-agent-smoky.vercel.app) · 🎥 **Demo video:** _Loom coming soon_

```bash
python -m app.agent stripe.com     # brief prints in ~30-60s with a live tool trace
```

## Design

```mermaid
flowchart LR
    U[domain] --> L{Agent loop\nmax 8 tool calls}
    L -->|1st| C[crm_lookup\nREAD-ONLY key]
    L --> E[enrich_company\ncached vendor credits]
    L --> P[fetch_public_info\nhome/about/blog/pricing]
    C & E & P --> L
    L --> B[Pre-call brief\nMarkdown, <450 words]
```

- **~200 lines of loop, zero frameworks** ([app/agent.py](app/agent.py)). The Messages API tool-use cycle, a call budget, a trace, and error piping (tool exceptions go back to the model as results, not crashes). Small enough to read in one sitting — that's the point.
- **Least-privilege by construction:** the CRM tool uses a deliberately read-only HubSpot service key. A research agent that *can't* write is a security decision, not an accident.
- **Credit-aware:** enrichment results cache by domain; repeat research on the same account costs zero vendor credits.
- **The loop is tested with a scripted fake model** — tool budget enforcement, result feedback, and error handling run in CI with no API keys.
- **Offering-aware, config-driven:** pain-mapping reads [config/offering.md](config/offering.md); swap it and the agent researches for your product.
- **Output is written to be read by a human, not a parser.** Model output is normalised to plain ASCII punctuation — em dashes and smart quotes are a tell of machine-written text and break CSV exports — and the brief renders as real headings and lists rather than raw markdown.

## Observed metrics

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

`cp .env.example .env`, add keys, then the CLI above or `python -m app.main` for the gated web demo (input a domain, watch the tool trace, read the brief).

## License

MIT
