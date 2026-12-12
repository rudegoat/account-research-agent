"""The agent's three tools. Each returns a compact JSON-able dict.

crm_lookup uses a deliberately READ-ONLY HubSpot service key: a research
agent must not be able to write to the CRM. The only HubSpot calls are
search, association reads, and a batch read of those deal ids. Deals are
not loaded with a name search, which can attach another company's deals.

Enrichment results are cached by domain so a repeat on the same machine
costs no vendor credits. The cache file is local; serverless instances do
not share it. A cache that cannot be written does not fail the lookup.
"""
import json
import logging
import re

import httpx

from app import config, credentials
from app.safety import clean_path, normalize_domain, redact

log = logging.getLogger(__name__)

MAX_PAGE_BYTES = 200_000

_HUBSPOT_POSTS = {
    "/crm/v3/objects/companies/search",
    "/crm/v3/objects/contacts/search",
    "/crm/v3/objects/deals/batch/read",
}
_COMPANY_ID = re.compile(r"^[0-9]{1,20}$")

TOOL_DEFS = [
    {"name": "crm_lookup",
     "description": "Look up existing contacts, companies, and deals for a company "
                    "domain in our CRM. Always call this first — it tells you if this "
                    "is a net-new account or an existing relationship. Read-only.",
     "input_schema": {"type": "object", "properties": {
         "domain": {"type": "string", "description": "company domain, e.g. acme.com"}},
         "required": ["domain"]}},
    {"name": "enrich_company",
     "description": "Firmographics for a domain from B2B data vendors (with a free "
                    "scrape fallback): industry, headcount, location, founded, description.",
     "input_schema": {"type": "object", "properties": {
         "domain": {"type": "string"}}, "required": ["domain"]}},
    {"name": "fetch_public_info",
     "description": "Fetch and clean the text of the company's public pages. "
                    "path '' = homepage; try '/about', '/blog', '/careers', '/pricing' "
                    "for positioning, momentum, and team signals.",
     "input_schema": {"type": "object", "properties": {
         "domain": {"type": "string"},
         "path": {"type": "string", "default": ""}}, "required": ["domain"]}},
]


def _fixture(name: str, domain: str):
    path = config.FIXTURES_DIR / f"{name}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get(domain, data.get("_default", {}))


def _hubspot_post(client: httpx.Client, path: str, payload: dict):
    if path not in _HUBSPOT_POSTS:
        raise RuntimeError("refusing HubSpot call that is not a read")
    return client.post(path, json=payload)


def _hubspot_get_deals(client: httpx.Client, company_id: str):
    if not _COMPANY_ID.fullmatch(company_id):
        raise RuntimeError("refusing HubSpot call that is not a read")
    path = f"/crm/v4/objects/companies/{company_id}/associations/deals"
    return client.get(path)


def _deals_for_company(client: httpx.Client, company_id: str) -> list:
    if not _COMPANY_ID.fullmatch(str(company_id)):
        return []
    resp = _hubspot_get_deals(client, str(company_id))
    if resp.status_code != 200:
        return []
    ids = []
    for row in resp.json().get("results", [])[:5]:
        deal_id = row.get("toObjectId")
        if deal_id is not None and _COMPANY_ID.fullmatch(str(deal_id)):
            ids.append({"id": str(deal_id)})
    if not ids:
        return []
    read = _hubspot_post(
        client,
        "/crm/v3/objects/deals/batch/read",
        {"properties": ["dealname", "dealstage", "amount"], "inputs": ids},
    )
    if read.status_code != 200:
        return []
    return [row.get("properties", {}) for row in read.json().get("results", [])]


def crm_lookup(domain: str) -> dict:
    if config.MOCK:
        return _fixture("crm_lookup", domain)
    host = normalize_domain(domain)
    if not host:
        return {"error": "domain not allowed", "companies": [], "contacts": [],
                "deals": [], "net_new": True}
    if credentials.is_byok():
        return {
            "companies": [],
            "contacts": [],
            "deals": [],
            "net_new": True,
            "note": "CRM was not queried. Bring-your-own-key runs do not use the demo HubSpot workspace.",
        }
    headers = {"Authorization": f"Bearer {credentials.hubspot_token()}"}
    out = {"companies": [], "contacts": [], "deals": []}
    with httpx.Client(base_url=config.HUBSPOT_BASE_URL, headers=headers,
                      timeout=config.HTTP_TIMEOUT) as client:
        company_id = ""
        for object_type, filters, props in [
            ("companies", [{"propertyName": "domain", "operator": "EQ", "value": host}],
             ["name", "industry", "numberofemployees", "icp_score"]),
            ("contacts", [{"propertyName": "email", "operator": "CONTAINS_TOKEN",
                           "value": f"*@{host}"}],
             ["firstname", "lastname", "jobtitle", "email", "icp_score", "hs_lead_status"]),
        ]:
            resp = _hubspot_post(
                client,
                f"/crm/v3/objects/{object_type}/search",
                {"filterGroups": [{"filters": filters}], "properties": props, "limit": 10},
            )
            if resp.status_code == 200:
                rows = resp.json().get("results", [])
                out[object_type] = [row.get("properties", {}) for row in rows]
                if object_type == "companies" and rows:
                    company_id = str(rows[0].get("id", ""))
        if company_id:
            out["deals"] = _deals_for_company(client, company_id)
    out["net_new"] = not (out["companies"] or out["contacts"])
    return out


def _remember(domain: str, result: dict) -> None:
    if not (result.get("name") or result.get("description")):
        return
    cache_path = config.STATE_DIR / "enrich_cache.json"
    try:
        cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
        if not isinstance(cache, dict):
            cache = {}
        cache[domain] = result
        config.STATE_DIR.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(cache), encoding="utf-8")
    except OSError:
        log.warning("enrichment cache is not writable")


def enrich_company(domain: str) -> dict:
    if config.MOCK:
        return _fixture("enrich_company", domain)
    host = normalize_domain(domain)
    if not host:
        return {"error": "domain not allowed"}
    cache_path = config.STATE_DIR / "enrich_cache.json"
    try:
        cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
    except (OSError, json.JSONDecodeError):
        cache = {}
    if isinstance(cache, dict) and host in cache:
        return cache[host]

    result: dict = {}
    aiark = credentials.aiark_key()
    if aiark:
        try:
            resp = httpx.post(
                "https://api.ai-ark.com/api/developer-portal/v1/companies",
                headers={"X-TOKEN": aiark,
                         "Content-Type": "application/json"},
                json={"account": {"domain": {"any": {"include": [host]}}},
                      "page": 0, "size": 1},
                timeout=config.HTTP_TIMEOUT)
            resp.raise_for_status()
            rows = resp.json().get("content") or []
            if rows:
                summary = rows[0].get("summary") or {}
                hq = (rows[0].get("location") or {}).get("headquarter") or {}

                def clean(value):
                    return "" if value in (None, "None") else str(value)[:200]

                result = {"source": "aiark", "name": clean(summary.get("name")),
                          "industry": clean(summary.get("industry")),
                          "employees": clean((summary.get("staff") or {}).get("total")),
                          "founded": clean(summary.get("founded_year")),
                          "city": clean(hq.get("city")), "country": clean(hq.get("country")),
                          "description": clean(summary.get("description"))[:400]}
        except httpx.HTTPError as exc:
            log.warning("aiark enrich failed: %s", type(exc).__name__)
    if not result:
        page = fetch_public_info(host, "")
        result = {"source": "domain_scrape",
                  "description": page.get("text", "")[:400]}
    _remember(host, result)
    return result


_TAG_RE = re.compile(r"<script.*?</script>|<style.*?</style>|<[^>]+>", re.DOTALL)


def _guard_redirect(response: httpx.Response) -> None:
    if not response.is_redirect:
        return
    location = response.headers.get("location", "")
    if not location:
        return
    nxt = str(response.url.join(location))
    host = httpx.URL(nxt).host or ""
    if host and normalize_domain(host) is None:
        raise httpx.HTTPError("redirect host is not allowed")


def fetch_public_info(domain: str, path: str = "") -> dict:
    if config.MOCK:
        key = f"{domain}{path or ''}"
        return _fixture("public_info", key)
    host = normalize_domain(domain)
    if not host:
        return {"url": "", "error": "domain not allowed"}
    cleaned = clean_path(path)
    if cleaned is None:
        return {"url": "", "error": "path not allowed"}
    url = f"https://{host}{cleaned}"
    try:
        with httpx.Client(
            timeout=config.HTTP_TIMEOUT,
            follow_redirects=True,
            max_redirects=3,
            event_hooks={"response": [_guard_redirect]},
        ) as client:
            with client.stream(
                "GET", url, headers={"User-Agent": "account-research-agent/1.0"}
            ) as resp:
                resp.raise_for_status()
                ctype = (resp.headers.get("content-type") or "").lower()
                if ctype and "html" not in ctype and "text" not in ctype and "xml" not in ctype:
                    return {"url": url, "error": "page is not text"}
                chunks = []
                total = 0
                for chunk in resp.iter_bytes():
                    remain = MAX_PAGE_BYTES - total
                    if remain <= 0:
                        break
                    chunks.append(chunk[:remain])
                    total += len(chunks[-1])
                raw = b"".join(chunks)
    except httpx.HTTPError as exc:
        return {"url": url, "error": redact(str(exc), 150)}
    text = _TAG_RE.sub(" ", raw.decode("utf-8", errors="replace"))
    text = re.sub(r"\s+", " ", text).strip()
    return {"url": url, "text": text[:4000]}


REGISTRY = {"crm_lookup": crm_lookup, "enrich_company": enrich_company,
            "fetch_public_info": fetch_public_info}
