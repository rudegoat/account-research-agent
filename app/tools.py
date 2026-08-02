"""The agent's three tools. Each returns a compact JSON-able dict.

crm_lookup uses a deliberately READ-ONLY HubSpot service key: a research
agent must not be able to write to the CRM. Enrichment results are cached
by domain so repeat research costs no vendor credits.
"""
import json
import logging
import re

import httpx

from app import config

log = logging.getLogger(__name__)

TOOL_DEFS = [
    {"name": "crm_lookup",
     "description": "Look up existing contacts, companies, and deals for a company "
                    "domain in our CRM. Always call this first — it tells you if this "
                    "is a net-new account or an existing relationship.",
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


def crm_lookup(domain: str) -> dict:
    if config.MOCK:
        return _fixture("crm_lookup", domain)
    headers = {"Authorization": f"Bearer {config.HUBSPOT_TOKEN}"}
    out = {"companies": [], "contacts": [], "deals": []}
    with httpx.Client(base_url=config.HUBSPOT_BASE_URL, headers=headers,
                      timeout=config.HTTP_TIMEOUT) as client:
        for object_type, filters, props in [
            ("companies", [{"propertyName": "domain", "operator": "EQ", "value": domain}],
             ["name", "industry", "numberofemployees", "icp_score"]),
            ("contacts", [{"propertyName": "email", "operator": "CONTAINS_TOKEN",
                           "value": f"*@{domain}"}],
             ["firstname", "lastname", "jobtitle", "email", "icp_score", "hs_lead_status"]),
        ]:
            resp = client.post(f"/crm/v3/objects/{object_type}/search",
                               json={"filterGroups": [{"filters": filters}],
                                     "properties": props, "limit": 10})
            if resp.status_code == 200:
                out[object_type] = [r["properties"] for r in resp.json().get("results", [])]
        name = out["companies"][0].get("name") if out["companies"] else ""
        if name:
            resp = client.post("/crm/v3/objects/deals/search",
                               json={"query": name, "properties":
                                     ["dealname", "dealstage", "amount"], "limit": 5})
            if resp.status_code == 200:
                out["deals"] = [r["properties"] for r in resp.json().get("results", [])]
    out["net_new"] = not (out["companies"] or out["contacts"])
    return out


def enrich_company(domain: str) -> dict:
    if config.MOCK:
        return _fixture("enrich_company", domain)
    cache_path = config.STATE_DIR / "enrich_cache.json"
    cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
    if domain in cache:
        return cache[domain]

    result: dict = {}
    if config.AIARK_API_KEY:
        try:
            resp = httpx.post(
                "https://api.ai-ark.com/api/developer-portal/v1/companies",
                headers={"X-TOKEN": config.AIARK_API_KEY,
                         "Content-Type": "application/json"},
                json={"account": {"domain": {"any": {"include": [domain]}}},
                      "page": 0, "size": 1},
                timeout=config.HTTP_TIMEOUT)
            resp.raise_for_status()
            rows = resp.json().get("content") or []
            if rows:
                s = rows[0].get("summary") or {}
                hq = (rows[0].get("location") or {}).get("headquarter") or {}
                clean = lambda v: "" if v in (None, "None") else str(v)  # noqa: E731
                result = {"source": "aiark", "name": clean(s.get("name")),
                          "industry": clean(s.get("industry")),
                          "employees": clean((s.get("staff") or {}).get("total")),
                          "founded": clean(s.get("founded_year")),
                          "city": clean(hq.get("city")), "country": clean(hq.get("country")),
                          "description": clean(s.get("description"))[:400]}
        except httpx.HTTPError as exc:
            log.warning("aiark enrich failed: %s", exc)
    if not result:
        page = fetch_public_info(domain, "")
        result = {"source": "domain_scrape",
                  "description": page.get("text", "")[:400]}
    config.STATE_DIR.mkdir(parents=True, exist_ok=True)
    cache[domain] = result
    cache_path.write_text(json.dumps(cache), encoding="utf-8")
    return result


_TAG_RE = re.compile(r"<script.*?</script>|<style.*?</style>|<[^>]+>", re.DOTALL)


def fetch_public_info(domain: str, path: str = "") -> dict:
    if config.MOCK:
        key = f"{domain}{path or ''}"
        return _fixture("public_info", key)
    url = f"https://{domain}{path if path.startswith('/') else '/' + path if path else ''}"
    try:
        resp = httpx.get(url, timeout=config.HTTP_TIMEOUT, follow_redirects=True,
                         headers={"User-Agent": "account-research-agent/1.0"})
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        return {"url": url, "error": str(exc)[:150]}
    text = _TAG_RE.sub(" ", resp.text)
    text = re.sub(r"\s+", " ", text).strip()
    return {"url": url, "text": text[:4000]}


REGISTRY = {"crm_lookup": crm_lookup, "enrich_company": enrich_company,
            "fetch_public_info": fetch_public_info}
