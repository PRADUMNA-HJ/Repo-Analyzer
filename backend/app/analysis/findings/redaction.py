"""Centralized secret redaction utility.

Ensures potential credentials, tokens, private keys, and passwords are never
emitted into findings, logs, API responses, source excerpts, or PDF dossiers.
"""
import re
from typing import Optional

_SECRET_PATTERNS = [
    # Private key blocks
    (re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"), "[REDACTED_PRIVATE_KEY]"),
    # AWS access keys
    (re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), "[REDACTED_AWS_KEY]"),
    # GitHub tokens
    (re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_]{20,}\b"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"), "[REDACTED_GITHUB_TOKEN]"),
    # OpenAI / Anthropic / Stripe-like keys
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}\b"), "[REDACTED_API_KEY]"),
    # Google API keys
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}\b"), "[REDACTED_API_KEY]"),
    # Bearer tokens
    (re.compile(r"(Bearer\s+)[A-Za-z0-9\-\._~\+\/]+=*", re.IGNORECASE), r"\1[REDACTED_TOKEN]"),
    # Key=value / Key: value assignments for sensitive identifiers
    (
        re.compile(
            r"((?:password|passwd|pwd|secret|secret_key|api_key|apikey|access_token|auth_token|private_key|client_secret|db_password|token)\s*[:=]\s*)(['\"])([^'\"]{4,})(\2)",
            re.IGNORECASE,
        ),
        r"\1\2[REDACTED_SECRET]\4",
    ),
    # Database URL credentials
    (
        re.compile(r"((?:postgres|postgresql|mysql|mongodb|redis)(?:\+[a-z0-9]+)?://[^:\s]+:)([^@\s]+)(@)", re.IGNORECASE),
        r"\1[REDACTED_PASSWORD]\3",
    ),
]


def redact_secrets(text: Optional[str]) -> Optional[str]:
    """Redact potential credentials and secrets from a string."""
    if text is None:
        return None
    sanitized = text
    for pattern, replacement in _SECRET_PATTERNS:
        sanitized = pattern.sub(replacement, sanitized)
    return sanitized


def build_safe_excerpt(
    content: str,
    start_line: int,
    end_line: Optional[int] = None,
    context_lines: int = 2,
    max_chars: int = 900,
) -> str:
    """Extract a bounded, numbered, secret-redacted excerpt around target lines."""
    lines = content.splitlines()
    if not lines:
        return ""
    s = max(1, start_line - context_lines)
    e = min(len(lines), (end_line or start_line) + context_lines)
    snippet_lines = []
    for idx in range(s, e + 1):
        safe_line = redact_secrets(lines[idx - 1]) or ""
        if len(safe_line) > 200:
            safe_line = safe_line[:200] + "..."
        snippet_lines.append(f"{idx:>4} | {safe_line}")
    joined = "\n".join(snippet_lines)
    if len(joined) > max_chars:
        joined = joined[:max_chars] + "\n... [excerpt truncated]"
    return joined
