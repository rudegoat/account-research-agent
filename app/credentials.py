"""Per-request API keys.

A bring-your-own-key run uses only the keys in that request. It never falls
back to the owner's environment keys, and those request keys are scrubbed
from log records while the request is in flight. They are not stored.
"""
import logging
from contextvars import ContextVar, Token
from dataclasses import dataclass

from app import config

_MIN_SECRET = 8


@dataclass(frozen=True)
class RequestCredentials:
    anthropic: str
    aiark: str
    hubspot: str
    byok: bool


_current: ContextVar[RequestCredentials | None] = ContextVar(
    "request_credentials", default=None
)


def use(creds: RequestCredentials) -> Token:
    return _current.set(creds)


def reset(token: Token) -> None:
    _current.reset(token)


def is_byok() -> bool:
    creds = _current.get()
    return bool(creds and creds.byok)


def anthropic_key() -> str:
    creds = _current.get()
    if creds is not None:
        return creds.anthropic
    return config.ANTHROPIC_API_KEY


def aiark_key() -> str:
    creds = _current.get()
    if creds is not None:
        return creds.aiark
    return config.AIARK_API_KEY


def hubspot_token() -> str:
    creds = _current.get()
    if creds is not None:
        return creds.hubspot
    return config.HUBSPOT_TOKEN


def active_secrets() -> list[str]:
    creds = _current.get()
    if creds is None:
        return []
    return [value for value in (creds.anthropic, creds.aiark, creds.hubspot) if len(value) >= _MIN_SECRET]


def install_secret_redaction() -> None:
    """Replace log text that contains the keys for the current request."""
    if getattr(install_secret_redaction, "_done", False):
        return
    install_secret_redaction._done = True  # type: ignore[attr-defined]
    previous = logging.getLogRecordFactory()

    def factory(*args, **kwargs):
        record = previous(*args, **kwargs)
        secrets = active_secrets()
        if not secrets:
            return record

        def scrub(value):
            if not isinstance(value, str):
                return value
            for secret in secrets:
                value = value.replace(secret, "[redacted]")
            return value

        record.msg = scrub(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(scrub(item) for item in record.args)
        elif isinstance(record.args, dict):
            record.args = {key: scrub(value) for key, value in record.args.items()}
        return record

    logging.setLogRecordFactory(factory)


install_secret_redaction()
