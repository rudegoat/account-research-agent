"""HTML for the demo page. Sample results are rendered from the fixture files."""
import html
import json
import re

from app import config
from app.ratelimit import byok_limit, limits
from app.writes import write_report

# Exact slices of fixtures/real_public_run.json. The page only shows a sentence
# when that sentence is still in the fetched text.
_EXCERPTS = (
    ("", "Homepage", "Where your teams plan, build, and review software"),
    ("/about", "About", "Founded in 2019, Linear has become the tool of choice for more than 50,000 companies (including OpenAI, Coinbase, and Ramp) to plan, build, and ship their products."),
    ("/careers", "Careers", "Help us craft high-quality tools"),
    ("/pricing", "Pricing", "Free $0 Free for everyone"),
    ("/pricing", "Pricing", "Basic $10 per user/month"),
    ("/pricing", "Pricing", "Business $16 per user/month"),
)
_LOCATIONS = (
    "Europe, North America",
    "London, North America",
    "Australia, Singapore",
    "North America",
    "Singapore",
    "Europe",
)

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


def _table(caption: str, headers: list[tuple[str, bool]], rows: list[list[str]], limit: bool = False) -> str:
    head = "".join(
        f'<th class="{"num" if numeric else ""}" scope="col">{_esc(label)}</th>'
        for label, numeric in headers
    )
    body = "".join(f"<tr>{''.join(cells)}</tr>" for cells in rows)
    limited = " limit" if limit else ""
    return (
        f'<div class="table-card"><div class="table-wrap{limited}"><table><caption>{_esc(caption)}</caption>'
        f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div></div>"
    )


def careers_roles(text: str) -> list[dict]:
    """Split the careers fetch on its own 'Learn more' markers.

    A category label is glued to the first role with a word joiner. Titles and
    locations are returned only when they still occur in the source text.
    """
    start = text.rfind("Open roles")
    if start < 0:
        return []
    block = text[start + len("Open roles"):]
    end = block.find("Core product")
    if end != -1:
        block = block[:end]
    roles = []
    for chunk in re.split(r"Learn more\s*→?", block):
        if "\u2060" in chunk:
            chunk = chunk.split("\u2060", 1)[1]
        chunk = " ".join(chunk.split()).strip()
        if not chunk:
            continue
        title, location = chunk, ""
        for option in _LOCATIONS:
            if chunk.endswith(option):
                title = chunk[: -len(option)].strip(" ,")
                location = option
                break
        if not title or title not in text:
            continue
        if location and location not in text:
            continue
        roles.append({"title": title, "location": location})
    return roles


def sample_panel() -> str:
    run = _fixture("real_public_run.json")
    pages = {str(page.get("path") or ""): page for page in run.get("pages") or []}
    excerpt_rows = []
    for path, label, needle in _EXCERPTS:
        text = str((pages.get(path) or {}).get("text") or "")
        if needle not in text:
            continue
        excerpt_rows.append([_td(label), _td(needle)])
    careers = str((pages.get("/careers") or {}).get("text") or "")
    role_rows = [
        [_td(role["title"]), _td(role["location"] or "")]
        for role in careers_roles(careers)
    ]
    crm = _fixture("crm_lookup.json")["brightloop-example.io"]
    contact = (crm.get("contacts") or [{}])[0]
    name = f"{contact.get('firstname', '')} {contact.get('lastname', '')}".strip()
    contact_rows = [[
        _td(name),
        _td(contact.get("jobtitle")),
        _td(contact.get("email"), html_ok=True).replace(
            _esc(contact.get("email")),
            f'<span class="mono">{_esc(contact.get("email"))}</span>',
            1,
        ),
        _td(str(contact.get("hs_lead_status") or "")),
    ]]
    label = str(run.get("label") or "Real run")
    domain = str(run.get("domain") or "")
    writes = write_report(domain)
    actions = "".join(f"<li>{_esc(item)}</li>" for item in writes["actions"])
    return f"""
<div class="pills">
  <span class="pill accent">{_esc(label)}</span>
  <span class="pill">Public pages</span>
  <span class="pill mono">{_esc(domain)}</span>
</div>
{_table(f"Public pages, {label}", [("Page", False), ("Excerpt", False)], excerpt_rows)}
{_table("Open roles on the careers page", [("Role", False), ("Location", False)], role_rows, limit=True)}
<div class="pills"><span class="pill">Synthetic</span></div>
{_table("Synthetic CRM contact", [("Name", False), ("Title", False), ("Email", False), ("Lead status", False)], contact_rows)}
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
        .replace("<!--BYOK_HOUR-->", _esc(byok_limit()))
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
