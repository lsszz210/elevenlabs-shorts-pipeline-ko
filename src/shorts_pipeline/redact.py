"""Mask API keys and auth headers before text reaches logs, manifests or exceptions."""

from __future__ import annotations

import re
from typing import Iterable

REDACTED = "[REDACTED]"

_BEARER_RE = re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-~+/=]{4,}")
_HEADER_KEY_RE = re.compile(r"(?i)((?:x-api-key|xi-api-key|api[_-]?key)\s*[:=]\s*)[\"']?[A-Za-z0-9._\-]{4,}[\"']?")
_SK_TOKEN_RE = re.compile(r"\bsk_[A-Za-z0-9_\-]{16,}\b")
_QUERY_KEY_RE = re.compile(r"(?i)([?&](?:key|api_key|token)=)[^&\s\"']+")


def redact(text: str, secrets: Iterable[str] | None = None) -> str:
    """Return ``text`` with secret values and key-shaped tokens masked."""
    if not isinstance(text, str) or not text:
        return text
    out = text
    if secrets:
        for secret in secrets:
            if isinstance(secret, str) and len(secret) >= 4:
                out = out.replace(secret, REDACTED)
    out = _BEARER_RE.sub(lambda m: m.group(1) + REDACTED, out)
    out = _HEADER_KEY_RE.sub(lambda m: m.group(1) + REDACTED, out)
    out = _SK_TOKEN_RE.sub(REDACTED, out)
    out = _QUERY_KEY_RE.sub(lambda m: m.group(1) + REDACTED, out)
    return out
