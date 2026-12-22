"""Stable, line-number-independent finding fingerprint generator."""
import hashlib
import re


def normalize_path(file_path: str | None) -> str:
    if not file_path:
        return ""
    p = file_path.replace("\\", "/").strip().lower()
    while p.startswith("./"):
        p = p[2:]
    return p.lstrip("/")


def normalize_signature(value: str | None) -> str:
    if not value:
        return ""
    cleaned = re.sub(r"\s+", " ", value.strip().lower())
    return cleaned[:160]


def compute_finding_fingerprint(
    rule_id: str,
    repository_name: str,
    file_path: str | None = None,
    symbol_name: str | None = None,
    signature: str | None = None,
) -> str:
    """Compute a deterministic SHA-256 fingerprint for a finding.

    Deliberately excludes volatile line numbers so findings remain traceable
    across commits even when surrounding code shifts vertically.
    """
    parts = [
        rule_id.strip().upper(),
        (repository_name or "unknown").strip().lower(),
        normalize_path(file_path),
        normalize_signature(symbol_name),
        normalize_signature(signature),
    ]
    raw = "|".join(parts).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()
