"""Gestructureerde logging met automatische redactie van geheimen en documentinhoud."""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

REDACTED = "[REDACTED]"
TRUNCATED_CONTENT = "[INHOUD_WEGGELATEN]"

SENSITIVE_KEY_NAMES: frozenset[str] = frozenset(
    {
        "password",
        "passwd",
        "api_key",
        "gemini_api_key",
        "secret",
        "token",
        "session_token",
        "csrf_token",
        "x-csrf-token",
        "cookie",
        "set-cookie",
        "authorization",
        "database_url",
        "database_admin_url",
    }
)

DOCUMENT_CONTENT_KEYS: frozenset[str] = frozenset(
    {
        "content",
        "raw_text",
        "document_text",
        "chunk_content",
        "prompt",
    }
)

_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # Google API keys
    (re.compile(r"AIza[0-9A-Za-z_\-]{15,}"), REDACTED),
    # Bearer tokens
    (re.compile(r"(?i)(Bearer\s+)\S+"), rf"\1{REDACTED}"),
    # Session cookie values
    (re.compile(r"(?i)(vdb_session=)[^;\s'\"]+"), rf"\1{REDACTED}"),
    # Key=value pairs voor geheimen in vrije tekst
    (
        re.compile(
            r"(?i)\b(password|passwd|api_key|gemini_api_key|secret|csrf_token|"
            r"session_token|authorization|cookie|set-cookie)\s*([=:])\s*['\"]?[^\s,;'\"&]+"
        ),
        rf"\1\2{REDACTED}",
    ),
)

_RESERVED_RECORD_ATTRS: frozenset[str] = frozenset(
    {
        "name",
        "msg",
        "args",
        "levelname",
        "levelno",
        "pathname",
        "filename",
        "module",
        "exc_info",
        "exc_text",
        "stack_info",
        "lineno",
        "funcName",
        "created",
        "msecs",
        "relativeCreated",
        "thread",
        "threadName",
        "processName",
        "process",
        "message",
        "asctime",
        "taskName",
    }
)


def redact_text(value: str) -> str:
    """Verberg bekende geheime patronen in een willekeurige logtekst."""
    cleaned = value
    for pattern, replacement in _SECRET_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


def _sanitize_value(key: str, value: Any) -> Any:
    """Sanitize een sleutel-waardepaar voordat het wordt gelogd."""
    lowered = key.lower()
    if any(sensitive in lowered for sensitive in SENSITIVE_KEY_NAMES):
        return REDACTED
    if lowered in DOCUMENT_CONTENT_KEYS:
        return TRUNCATED_CONTENT
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, dict):
        return {str(k): _sanitize_value(str(k), v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_sanitize_value(key, item) for item in value]
    return value


class SecretRedactingFilter(logging.Filter):
    """Logfilter dat API-sleutels, wachtwoorden, cookies en documentinhoud maskeert."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_text(record.msg)
        if record.args:
            if isinstance(record.args, dict):
                record.args = {
                    str(k): _sanitize_value(str(k), v) for k, v in record.args.items()
                }
            elif isinstance(record.args, tuple):
                record.args = tuple(
                    redact_text(arg) if isinstance(arg, str) else arg
                    for arg in record.args
                )
        for attr in list(record.__dict__.keys()):
            if attr in _RESERVED_RECORD_ATTRS:
                continue
            record.__dict__[attr] = _sanitize_value(attr, record.__dict__[attr])
        return True


class JsonLogFormatter(logging.Formatter):
    """Formatter die logregels als gestructureerde JSON uitschrijft."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_text(record.getMessage()),
        }
        for attr, value in record.__dict__.items():
            if attr in _RESERVED_RECORD_ATTRS:
                continue
            payload[attr] = _sanitize_value(attr, value)
        if record.exc_info:
            payload["exception"] = redact_text(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(level: str = "INFO") -> None:
    """Configureer de root-logger met JSON-uitvoer en automatische secret-redactie."""
    root = logging.getLogger()
    root.setLevel(level.upper())

    handler = logging.StreamHandler()
    handler.setFormatter(JsonLogFormatter())
    handler.addFilter(SecretRedactingFilter())

    root.handlers = [handler]
