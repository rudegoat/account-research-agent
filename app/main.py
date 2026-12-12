"""Web demo: domain in, sample brief or a live agent run out."""
import logging
import os
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from app import config, credentials
from app.agent import ProviderRejected, research
from app.present import render_not_found, render_page
from app.ratelimit import RateLimited, check, client_id_from
from app.safety import clean_user_key, normalize_domain, redact
from app.writes import write_report

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

MAX_BODY_BYTES = 4096
_PUBLIC = config.ROOT / "public"
_VIDEO = _PUBLIC / "walkthrough.mp4"
_POSTER = _PUBLIC / "walkthrough-poster.jpg"


def _docs_enabled() -> bool:
    """Swagger and the OpenAPI schema stay off unless ENABLE_DOCS is set."""
    return os.getenv("ENABLE_DOCS", "").strip().lower() in {"1", "true", "yes"}


def _wants_html(request: Request) -> bool:
    """Browsers navigate with text/html. API clients keep the JSON error."""
    accept = request.headers.get("accept", "")
    lower = accept.lower()
    if "text/html" not in lower:
        return False
    json_at = lower.find("application/json")
    if json_at == -1:
        return True
    return lower.find("text/html") < json_at


def _visitor_keys(body: dict) -> tuple[str, str] | None:
    """Return visitor (anthropic, aiark) keys, or None when this is a demo-key run.

    The values are not logged. A key that is not a single short token is rejected
    without being repeated in the error.
    """
    if "keys" not in body:
        return None
    raw = body.get("keys")
    if not isinstance(raw, dict):
        raise HTTPException(
            status_code=422,
            detail="Add an Anthropic API key, or use the demo access key instead.",
        )
    anthropic = clean_user_key(raw.get("anthropic"))
    aiark = clean_user_key(raw.get("aiark"))
    if anthropic is None or aiark is None:
        raise HTTPException(
            status_code=422,
            detail="That API key does not look valid. Paste the key from the provider console, with no spaces.",
        )
    if not anthropic:
        raise HTTPException(
            status_code=422,
            detail="Add an Anthropic API key, or use the demo access key instead.",
        )
    return anthropic, aiark


def _public_result(domain: str, result: dict) -> dict:
    trace = []
    for item in (result.get("trace") or [])[:12]:
        if not isinstance(item, dict):
            continue
        raw_input = item.get("input") if isinstance(item.get("input"), dict) else {}
        safe_input = {}
        for key, value in list(raw_input.items())[:6]:
            if isinstance(value, (int, float, bool)) or value is None:
                safe_input[str(key)[:40]] = value
            else:
                safe_input[str(key)[:40]] = str(value)[:200]
        summary = redact(str(item.get("summary", "")))
        if "Traceback" in summary or "sk-" in summary:
            summary = "Tool returned an error."
        trace.append({
            "n": item.get("n"),
            "tool": str(item.get("tool", ""))[:40],
            "input": safe_input,
            "summary": summary,
        })
    brief = result.get("brief") if isinstance(result.get("brief"), str) else ""
    calls = result.get("tool_calls")
    return {
        "domain": domain,
        "brief": brief[:8000],
        "trace": trace,
        "tool_calls": calls if isinstance(calls, int) else len(trace),
        "writes": write_report(domain),
    }


def create_app() -> FastAPI:
    """Build the demo app. Docs routes exist only when ENABLE_DOCS is set."""
    enabled = _docs_enabled()
    application = FastAPI(
        title="account-research-agent",
        version="1.0.0",
        docs_url="/docs" if enabled else None,
        redoc_url="/redoc" if enabled else None,
        openapi_url="/openapi.json" if enabled else None,
    )

    @application.middleware("http")
    async def limit_research_body(request: Request, call_next):
        if request.method == "POST" and request.url.path == "/research":
            chunks = []
            total = 0
            async for chunk in request.stream():
                total += len(chunk)
                if total > MAX_BODY_BYTES:
                    return JSONResponse(
                        {"detail": "That request is too large for this demo."},
                        status_code=413,
                    )
                chunks.append(chunk)
            request._body = b"".join(chunks)
        return await call_next(request)

    @application.get("/health")
    def health():
        return {"status": "ok", "mock": config.MOCK}

    @application.post("/research")
    def research_endpoint(payload: dict, request: Request,
                          x_webhook_secret: str = Header(default="")):
        body = payload if isinstance(payload, dict) else {}
        visitor = _visitor_keys(body)
        if visitor is None and config.WEBHOOK_SECRET and x_webhook_secret != config.WEBHOOK_SECRET:
            raise HTTPException(status_code=401, detail="invalid access key")
        raw_domain = body.get("domain")
        if not isinstance(raw_domain, str) or not raw_domain.strip():
            raise HTTPException(status_code=422, detail="Enter a company domain to research.")
        domain = normalize_domain(raw_domain)
        if not domain:
            raise HTTPException(
                status_code=422,
                detail="Enter a public company domain, like linear.app.",
            )
        if visitor is None:
            creds = credentials.RequestCredentials(
                anthropic=config.ANTHROPIC_API_KEY,
                aiark=config.AIARK_API_KEY,
                hubspot=config.HUBSPOT_TOKEN,
                byok=False,
            )
        else:
            creds = credentials.RequestCredentials(
                anthropic=visitor[0],
                aiark=visitor[1],
                hubspot="",
                byok=True,
            )
        try:
            check(client_id_from(request), byok=creds.byok)
        except RateLimited as limited:
            raise HTTPException(
                status_code=429,
                detail=str(limited),
                headers={"Retry-After": str(limited.retry_after)},
            )
        token = credentials.use(creds)
        try:
            try:
                result = research(domain)
            except ProviderRejected:
                raise HTTPException(
                    status_code=502,
                    detail="The Anthropic key was rejected. Check the key and that the account has API credits. Nothing was written.",
                )
            except Exception as exc:
                log.error("research failed: %s", type(exc).__name__)
                raise HTTPException(
                    status_code=502,
                    detail="The research run did not finish. Nothing was written. Try again in a minute.",
                )
        finally:
            credentials.reset(token)
        if not isinstance(result, dict):
            raise HTTPException(
                status_code=502,
                detail="The research run did not finish. Nothing was written. Try again in a minute.",
            )
        return _public_result(domain, result)

    @application.get("/", response_class=HTMLResponse)
    def page():
        return render_page()

    @application.exception_handler(404)
    async def not_found(request: Request, _exc: HTTPException):
        if _wants_html(request):
            return HTMLResponse(render_not_found(), status_code=404)
        return JSONResponse({"detail": "Not Found"}, status_code=404)

    @application.exception_handler(RequestValidationError)
    async def bad_request(_request: Request, _exc: RequestValidationError):
        return JSONResponse(
            {"detail": "Enter a company domain to research."},
            status_code=422,
        )

    if not os.getenv("VERCEL"):
        def _file(path: Path, media_type: str):
            if not path.is_file():
                raise HTTPException(status_code=404, detail="Not Found")
            return FileResponse(path, media_type=media_type)

        @application.api_route("/walkthrough.mp4", methods=["GET", "HEAD"], include_in_schema=False)
        def walkthrough_video():
            return _file(_VIDEO, "video/mp4")

        @application.api_route("/walkthrough-poster.jpg", methods=["GET", "HEAD"], include_in_schema=False)
        def walkthrough_poster():
            return _file(_POSTER, "image/jpeg")

    return application


app = create_app()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8004)
