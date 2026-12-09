"""HTML for the demo page. Sample results are rendered from the fixture files."""
import html
import json

from app import config
from app.format import render_markdown
from app.ratelimit import limits
from app.writes import write_report

_TEMPLATES = config.ROOT / "app" / "templates"


def _read(name: str) -> str:
    return (_TEMPLATES / name).read_text(encoding="utf-8")


def _esc(value: object) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _fixture(name: str) -> dict:
    return json.loads((config.FIXTURES_DIR / name).read_text(encoding="utf-8"))


def _td(value: object, numeric: bool = False, html_ok: bool = False) -> str:
    css = ' class="num"' if numeric else ""
    inner = str(value) if html_ok else _esc(value)
    return f"<td{css}>{inner}</td>"


def _table(caption: str, headers: list[tuple[str, bool]], rows: list[list[str]]) -> str:
    head = "".join(
        f'<th class="{"num" if numeric else ""}" scope="col">{_esc(label)}</th>'
        for label, numeric in headers
    )
    body = "".join(f"<tr>{''.join(cells)}</tr>" for cells in rows)
    return (
        f'<div class="table-wrap"><table><caption>{_esc(caption)}</caption>'
        f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"
    )


def _trace_summary(step: dict, crm: dict, enrich: dict, public: dict) -> str:
    tool = step.get("tool")
    if tool == "crm_lookup":
        contacts = crm.get("contacts") or []
        who = ""
        if contacts:
            who = f"{contacts[0].get('firstname', '')} {contacts[0].get('lastname', '')}".strip()
        state = "net-new" if crm.get("net_new") else "existing account"
        return (
            f"Sample CRM: {state}, {len(contacts)} contact ({who}), "
            f"{len(crm.get('deals') or [])} deals."
        )
    if tool == "enrich_company":
        return (
            f"Sample enrichment: {enrich.get('industry')}, {enrich.get('employees')} employees, "
            f"{enrich.get('city')}, founded {enrich.get('founded')}."
        )
    path = (step.get("input") or {}).get("path") or ""
    page = public.get(f"brightloop-example.io{path}") or {}
    label = "about" if path else "homepage"
    text = " ".join(str(page.get("text") or "").split())
    if len(text) > 110:
        text = text[:107] + "..."
    return f"Sample {label} text: {text}"


def sample_panel() -> str:
    sample = _fixture("sample_run.json")
    crm = _fixture("crm_lookup.json")["brightloop-example.io"]
    enrich = _fixture("enrich_company.json")["brightloop-example.io"]
    public = _fixture("public_info.json")
    company = (crm.get("companies") or [{}])[0]
    contact = (crm.get("contacts") or [{}])[0]
    domain = str(sample.get("domain") or "brightloop-example.io")
    name = f"{contact.get('firstname', '')} {contact.get('lastname', '')}".strip()
    status = str(contact.get("hs_lead_status") or "")
    firm_rows = [
        [_td("Name"), _td(enrich.get("name"))],
        [_td("Domain"), _td(domain, html_ok=True).replace(
            _esc(domain), f'<span class="mono">{_esc(domain)}</span>', 1
        )],
        [_td("Industry, enrichment"), _td(enrich.get("industry"))],
        [_td("Industry, CRM"), _td(company.get("industry"))],
        [_td("Employees"), _td(enrich.get("employees"))],
        [_td("Founded"), _td(enrich.get("founded"))],
        [_td("Headquarters"), _td(f"{enrich.get('city')}, {enrich.get('country')}")],
        [_td("ICP score"), _td(company.get("icp_score"))],
        [_td("Deals"), _td(len(crm.get("deals") or []))],
        [_td("Enrichment source"), _td(f"{enrich.get('source')} fixture")],
    ]
    contact_rows = [[
        _td(name),
        _td(contact.get("jobtitle")),
        _td(contact.get("email"), html_ok=True).replace(
            _esc(contact.get("email")),
            f'<span class="mono">{_esc(contact.get("email"))}</span>',
            1,
        ),
        _td(f'<span class="pill accent">{_esc(status)}</span>', html_ok=True),
        _td(contact.get("icp_score"), numeric=True),
    ]]
    trace_rows = []
    for step in sample.get("trace") or []:
        tool_input = step.get("input") or {}
        rendered = ", ".join(f"{key}={value}" for key, value in tool_input.items())
        trace_rows.append([
            _td(step.get("n"), numeric=True),
            _td(step.get("tool"), html_ok=True).replace(
                _esc(step.get("tool")), f'<span class="mono">{_esc(step.get("tool"))}</span>', 1
            ),
            _td(rendered, html_ok=True).replace(
                _esc(rendered), f'<span class="mono">{_esc(rendered)}</span>', 1
            ),
            _td(_trace_summary(step, crm, enrich, public)),
        ])
    writes = write_report(domain)
    actions = "".join(f"<li>{_esc(item)}</li>" for item in writes["actions"])
    calls = sample.get("tool_calls", len(sample.get("trace") or []))
    write_label = "Writes off" if not writes["enabled"] else "No write connector"
    return f"""
<div class="callout"><p><strong>Sample data.</strong> This brief was composed from the committed fixtures, not from a live model run. BrightLoop at brightloop-example.io is fictional. It is not the market-research company at brightloop.com. No Anthropic, HubSpot, or enrichment API was called.</p></div>
<div class="pills">
  <span class="pill accent">Sample data</span>
  <span class="pill">Fictional company</span>
  <span class="pill">Read-only CRM</span>
  <span class="pill">{_esc(write_label)}</span>
  <span class="pill">{_esc(calls)} tool calls</span>
</div>
{_table("Sample firmographics", [("Field", False), ("Value", False)], firm_rows)}
{_table("Sample CRM contact", [("Name", False), ("Title", False), ("Email", False), ("Lead status", False), ("ICP", True)], contact_rows)}
<p class="section-intro">The sample CRM record has no deals.</p>
{_table("Sample tool trace", [("#", True), ("Tool", False), ("Input", False), ("Result", False)], trace_rows)}
<div class="brief">{render_markdown(sample.get("brief") or "")}</div>
<h3>External writes</h3>
<ul>{actions}</ul>
"""


_HEADER = """
<header class="topbar">
  <div class="wrap bar">
    <a class="brand" href="/">
      <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true">
        <rect width="20" height="20" rx="6" fill="#4F46E5"/>
        <path d="M6 14.2 10 4.8l4 9.4h-1.7l-.8-2H8.5l-.8 2H6zm2.9-3.4h2.2L10 7.6 8.9 10.8z" fill="#fff"/>
      </svg>
      Account Research
    </a>
    <nav class="nav" aria-label="Primary">
      <a class="nav-link" href="https://github.com/rudegoat/account-research-agent">GitHub</a>
      <a class="nav-link" href="https://gtm-hub-bice.vercel.app">All projects</a>
      <a class="btn" href="mailto:surajsantlaniwork@gmail.com">Request access</a>
    </nav>
  </div>
</header>
"""

_FOOTER = """
<footer class="footer">
  <div class="wrap footer-row">
    <p>Built by Suraj Santlani — Growth &amp; GTM</p>
    <p class="footer-links">
      <a href="https://in.linkedin.com/in/freelancersuraj">LinkedIn</a>
      <a href="https://github.com/rudegoat">GitHub</a>
    </p>
  </div>
</footer>
"""


def _document(title: str, description: str, body: str, extra: str = "") -> str:
    css = _read("styles.css")
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="{_esc(description)}">
<title>{_esc(title)}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
{css}
</style>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
{_HEADER}
<main id="main">
{body}
</main>
{_FOOTER}
{extra}
</body>
</html>
"""


def render_page() -> str:
    per_hour, daily_cap = limits()
    body = (
        _read("main.html")
        .replace("<!--SAMPLE-->", sample_panel())
        .replace("<!--TOOL_BUDGET-->", _esc(config.MAX_TOOL_CALLS))
        .replace("<!--RATE_HOUR-->", _esc(per_hour))
        .replace("<!--RATE_DAY-->", _esc(daily_cap))
    )
    script = _read("demo.js")
    return _document(
        "Account Research Agent",
        "Give Account Research a company domain. It returns a pre-call brief from CRM, firmographics, and public pages.",
        body,
        f"<script>\n{script}\n</script>",
    )


def render_not_found() -> str:
    body = """
<section class="section">
  <div class="wrap">
    <div class="panel narrow">
      <div class="panel-body">
        <h1>Page not found</h1>
        <p class="lede">The research form lives on the home page.</p>
        <p><a class="btn" href="/">Back to the demo</a></p>
      </div>
    </div>
  </div>
</section>
"""
    return _document("Page not found — Account Research Agent", "That page is not part of this demo.", body)
