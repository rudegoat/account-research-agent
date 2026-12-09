import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
FIXTURES_DIR = ROOT / "fixtures"
STATE_DIR = Path(os.getenv("STATE_DIR", ROOT / ".state"))

MOCK = os.getenv("MOCK", "false").strip().lower() in {"1", "true", "yes"}
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
MODEL = os.getenv("MODEL", "claude-haiku-4-5-20251001")
HUBSPOT_TOKEN = os.getenv("HUBSPOT_TOKEN", "")           # read-only by design
AIARK_API_KEY = os.getenv("AIARK_API_KEY", "")
PROSPEO_API_KEY = os.getenv("PROSPEO_API_KEY", "")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "")
HUBSPOT_BASE_URL = os.getenv("HUBSPOT_BASE_URL", "https://api.hubapi.com")
HTTP_TIMEOUT = float(os.getenv("HTTP_TIMEOUT", "25"))
MAX_TOOL_CALLS = int(os.getenv("MAX_TOOL_CALLS", "8"))
# Hard ceiling even if DEMO_MAX_TOKENS is set absurdly high. A pre-call brief
# is a few hundred words; 2000 tokens is already more than the prompt allows.
OUTPUT_TOKEN_CEILING = 2000


def max_output_tokens() -> int:
    """Cap every model call. Read at request time so the env var is live."""
    try:
        raw = int(os.getenv("DEMO_MAX_TOKENS", "1200"))
    except (TypeError, ValueError):
        raw = 1200
    return max(256, min(raw, OUTPUT_TOKEN_CEILING))


def writes_enabled() -> bool:
    """External writes stay off unless ENABLE_WRITES is explicitly true."""
    return os.getenv("ENABLE_WRITES", "").strip().lower() in {"1", "true", "yes"}
