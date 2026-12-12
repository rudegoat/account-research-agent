"""Input bounds and redaction shared by the web demo and the tools.

Live runs accept a domain from the public internet and then fetch it. The
checks here keep that fetch on a normal hostname and keep tokens out of
anything we send back to the browser.
"""
import re

_HOST = re.compile(
    r"^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$"
)
_PATH = re.compile(r"^/[A-Za-z0-9._~/-]{0,80}$")
_BLOCKED_HOSTS = {"localhost", "localhost.localdomain", "metadata.google.internal"}
_SECRET = re.compile(
    r"(?i)(bearer\s+)\S+"
    r"|sk-ant-[A-Za-z0-9_\-]+"
    r"|sk-[A-Za-z0-9_\-]{8,}"
    r"|(?:api[_-]?key|token|secret|authorization)\s*[:=]\s*\S+"
    r"|([?&](?:key|token|secret|api_key)=)[^&\s]+"
)


def normalize_domain(raw: object) -> str | None:
    """Return a bare hostname, or None when the input is not a public domain."""
    if not isinstance(raw, str):
        return None
    domain = raw.strip().lower()
    if not domain or len(domain) > 2000:
        return None
    for prefix in ("https://", "http://"):
        if domain.startswith(prefix):
            domain = domain[len(prefix):]
            break
    domain = domain.split("/")[0].split("?")[0].split("#")[0]
    if domain.endswith("."):
        domain = domain[:-1]
    if domain.startswith("www.") and domain.count(".") >= 2:
        domain = domain[4:]
    if "@" in domain or ":" in domain or "\\" in domain or not domain:
        return None
    if (
        domain in _BLOCKED_HOSTS
        or domain.endswith(".local")
        or domain.endswith(".internal")
        or domain.endswith(".localhost")
    ):
        return None
    if not _HOST.fullmatch(domain):
        return None
    return domain


def clean_path(raw: object) -> str | None:
    """Return a same-site path, '' for the homepage, or None when it is rejected."""
    if raw is None:
        return ""
    if not isinstance(raw, str):
        return None
    path = raw.strip()
    if not path:
        return ""
    lowered = path.lower()
    if lowered.startswith("http://") or lowered.startswith("https://"):
        return None
    if not path.startswith("/"):
        path = "/" + path
    path = path.split("?", 1)[0].split("#", 1)[0]
    if ".." in path or "\\" in path or "//" in path:
        return None
    if not _PATH.fullmatch(path):
        return None
    return path


def redirect_allowed(url: str) -> bool:
    """Block redirects onto IP literals, localhost, and other non-public hosts."""
    try:
        import httpx
        host = httpx.URL(url).host or ""
    except Exception:
        return False
    if not host:
        return True
    return normalize_domain(host) is not None


def clean_user_key(raw: object) -> str | None:
    """Return '' when the field is empty, the token when it is a single line, or None."""
    if raw is None:
        return ""
    if not isinstance(raw, str):
        return None
    key = raw.strip()
    if not key:
        return ""
    if len(key) < 8 or len(key) > 200:
        return None
    if any(ord(char) < 33 or ord(char) > 126 for char in key):
        return None
    return key


def redact(text: str, limit: int = 180) -> str:
    cleaned = _SECRET.sub("[redacted]", text or "")
    try:
        from app.credentials import active_secrets
        for secret in active_secrets():
            cleaned = cleaned.replace(secret, "[redacted]")
    except Exception:
        pass
    cleaned = cleaned.replace("\n", " ")
    return cleaned[:limit]


def safe_error(exc: BaseException) -> dict:
    return {"error": redact(f"{type(exc).__name__}: {exc}")}


def bound_args(args: object) -> dict:
    """Drop unexpected tool arguments and cap the ones we keep."""
    if not isinstance(args, dict):
        return {}
    out: dict = {}
    for index, (key, value) in enumerate(args.items()):
        if index >= 6:
            break
        name = str(key)[:40]
        if isinstance(value, str):
            out[name] = value[:200]
        elif isinstance(value, (int, float, bool)) or value is None:
            out[name] = value
    return out
