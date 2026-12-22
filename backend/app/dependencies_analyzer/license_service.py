"""License risk classification helper (engineering compliance info, not legal advice)."""
from typing import Any, Dict, List, Tuple

_PERMISSIVE = {
    "MIT", "APACHE-2.0", "APACHE 2.0", "BSD-2-CLAUSE", "BSD-3-CLAUSE",
    "ISC", "0BSD", "UNLICENSE", "CC0-1.0", "MPL-2.0", "PSF-2.0", "PYTHON-2.0",
}
_RESTRICTIVE_REVIEW = {
    "GPL-2.0", "GPL-2.0-ONLY", "GPL-2.0-OR-LATER",
    "GPL-3.0", "GPL-3.0-ONLY", "GPL-3.0-OR-LATER",
    "AGPL-3.0", "AGPL-3.0-ONLY", "AGPL-3.0-OR-LATER",
    "LGPL-2.1", "LGPL-3.0", "SSPL-1.0", "BSL-1.1", "EUPL-1.2",
}


def classify_license(raw_spdx: str | None) -> Tuple[str | None, str | None, str]:
    """Return (normalized_spdx, license_name, risk_tier).

    Risk tiers: PERMISSIVE | REVIEW_REQUIRED | UNKNOWN.
    Never constitutes legal advice.
    """
    if not raw_spdx or not raw_spdx.strip():
        return None, None, "UNKNOWN"
    norm = raw_spdx.strip().upper()
    if any(tok in norm for tok in ("AGPL", "SSPL", "GPL-3", "GPL-2", "GPL")) or norm in _RESTRICTIVE_REVIEW:
        return raw_spdx.strip(), raw_spdx.strip(), "REVIEW_REQUIRED"
    if norm in _PERMISSIVE or "MIT" in norm or "APACHE" in norm or "BSD" in norm:
        return raw_spdx.strip(), raw_spdx.strip(), "PERMISSIVE"
    return raw_spdx.strip(), raw_spdx.strip(), "UNKNOWN"


def summarize_licenses(deps: List[Any]) -> Dict[str, Any]:
    counts: Dict[str, int] = {}
    risk_counts = {"PERMISSIVE": 0, "REVIEW_REQUIRED": 0, "UNKNOWN": 0}
    for d in deps:
        spdx = d.license_spdx or "Unknown"
        counts[spdx] = counts.get(spdx, 0) + 1
        r = d.license_risk or "UNKNOWN"
        risk_counts[r] = risk_counts.get(r, 0) + 1
    return {
        "by_spdx": dict(sorted(counts.items(), key=lambda x: -x[1])[:20]),
        "by_risk": risk_counts,
        "disclaimer": "License classifications are informational engineering compliance metadata, not legal advice.",
    }
