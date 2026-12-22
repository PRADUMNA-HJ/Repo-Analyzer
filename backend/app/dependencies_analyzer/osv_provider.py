"""Official OSV.dev REST API v1 client with persistent SQLAlchemy caching.

Verified official endpoints:
- POST https://api.osv.dev/v1/querybatch  -> returns {"results": [{"vulns": [{"id", "modified"}]}]}
- GET  https://api.osv.dev/v1/vulns/{id}  -> returns full OSV advisory record
"""
from datetime import datetime, timedelta, timezone
import logging
from typing import Any, Dict, List, Optional, Tuple
import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.part2 import VulnerabilityAdvisory

logger = logging.getLogger("reposcope.osv")

_OSV_ECOSYSTEM_MAP = {
    "npm": "npm",
    "PyPI": "PyPI",
    "Maven": "Maven",
    "Go": "Go",
    "crates.io": "crates.io",
}


def _extract_severity_and_cvss(payload: Dict[str, Any]) -> Tuple[str, Optional[float]]:
    """Extract source-provided severity without inventing classifications."""
    db_spec = payload.get("database_specific") or {}
    raw_sev = db_spec.get("severity")
    if isinstance(raw_sev, str):
        u = raw_sev.upper()
        if u in ("CRITICAL", "HIGH", "MEDIUM", "LOW"):
            return u, None
        if u == "MODERATE":
            return "MEDIUM", None

    cvss_score: Optional[float] = None
    for sev_entry in payload.get("severity") or []:
        if not isinstance(sev_entry, dict):
            continue
        score_str = str(sev_entry.get("score", ""))
        if score_str.replace(".", "", 1).isdigit():
            try:
                cvss_score = float(score_str)
                break
            except ValueError:
                pass
    if cvss_score is not None:
        if cvss_score >= 9.0:
            return "CRITICAL", cvss_score
        if cvss_score >= 7.0:
            return "HIGH", cvss_score
        if cvss_score >= 4.0:
            return "MEDIUM", cvss_score
        return "LOW", cvss_score
    return "UNKNOWN", None


def _extract_fixed_version(payload: Dict[str, Any]) -> Optional[str]:
    for aff in payload.get("affected") or []:
        for rng in aff.get("ranges") or []:
            for ev in rng.get("events") or []:
                if isinstance(ev, dict) and ev.get("fixed"):
                    return str(ev["fixed"])
    return None


class OSVProvider:
    """Queries OSV.dev in batches and caches advisory details in the database."""

    def __init__(self, base_url: Optional[str] = None, timeout: Optional[float] = None) -> None:
        self.base_url = (base_url or settings.OSV_API_BASE_URL).rstrip("/")
        self.timeout = timeout or settings.OSV_REQUEST_TIMEOUT
        self.cache_ttl = timedelta(hours=settings.ADVISORY_CACHE_TTL_HOURS)

    async def lookup_batch(
        self,
        db: AsyncSession,
        packages: List[Dict[str, Optional[str]]],
    ) -> Tuple[Dict[int, List[VulnerabilityAdvisory]], str, Optional[str]]:
        """Lookup vulnerabilities for packages [{ecosystem, name, version}].

        Returns:
            - matches_by_index: {idx: [VulnerabilityAdvisory, ...]}
            - status: COMPLETED | INCOMPLETE | UNAVAILABLE
            - error_message: optional explanation when degraded
        """
        queries: List[Dict[str, Any]] = []
        index_map: List[int] = []

        for idx, pkg in enumerate(packages):
            eco = _OSV_ECOSYSTEM_MAP.get(pkg.get("ecosystem") or "")
            name = pkg.get("name")
            ver = pkg.get("version")
            if not eco or not name or not ver:
                continue
            queries.append({
                "package": {"ecosystem": eco, "name": name},
                "version": ver,
            })
            index_map.append(idx)

        if not queries:
            return {}, "COMPLETED", None

        matches_by_idx: Dict[int, List[VulnerabilityAdvisory]] = {}
        vuln_ids_needed: Dict[str, List[int]] = {}
        degraded = False
        error_msg: Optional[str] = None

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                # Batch up to 100 queries per request
                for offset in range(0, len(queries), 100):
                    batch_q = queries[offset:offset + 100]
                    batch_idx = index_map[offset:offset + 100]
                    res = await client.post(f"{self.base_url}/querybatch", json={"queries": batch_q})
                    if res.status_code == 429:
                        degraded = True
                        error_msg = "OSV.dev rate limit reached; vulnerability scan incomplete."
                        break
                    if res.status_code >= 400:
                        degraded = True
                        error_msg = f"OSV.dev API returned HTTP {res.status_code}."
                        break
                    data = res.json()
                    results = data.get("results")
                    if not isinstance(results, list):
                        degraded = True
                        error_msg = "Malformed OSV.dev batch response."
                        break
                    for pos, entry in enumerate(results):
                        orig_idx = batch_idx[pos]
                        for v in (entry.get("vulns") or [])[:15]:
                            vid = v.get("id")
                            if vid:
                                vuln_ids_needed.setdefault(vid, []).append(orig_idx)

                if vuln_ids_needed:
                    now = datetime.now(timezone.utc)
                    # Check persistent cache first
                    cached_res = await db.execute(
                        select(VulnerabilityAdvisory).where(
                            VulnerabilityAdvisory.advisory_id.in_(list(vuln_ids_needed.keys()))
                        )
                    )
                    cached_map: Dict[str, VulnerabilityAdvisory] = {}
                    for adv in cached_res.scalars().all():
                        if adv.cached_at and (now - adv.cached_at.replace(tzinfo=timezone.utc if adv.cached_at.tzinfo is None else adv.cached_at.tzinfo)) <= self.cache_ttl:
                            cached_map[adv.advisory_id] = adv

                    # Fetch missing/stale advisories (capped to protect runtime)
                    missing_ids = [vid for vid in vuln_ids_needed if vid not in cached_map][:40]
                    for vid in missing_ids:
                        try:
                            v_res = await client.get(f"{self.base_url}/vulns/{vid}")
                            if v_res.status_code != 200:
                                degraded = True
                                continue
                            payload = v_res.json()
                            sev, cvss = _extract_severity_and_cvss(payload)
                            aliases = payload.get("aliases") or []
                            cve_id = next((a for a in aliases if str(a).startswith("CVE-")), vid if vid.startswith("CVE-") else None)
                            ghsa_id = next((a for a in aliases if str(a).startswith("GHSA-")), vid if vid.startswith("GHSA-") else None)
                            aff = (payload.get("affected") or [{}])[0]
                            pkg_info = aff.get("package") or {}

                            adv_obj = await db.get(VulnerabilityAdvisory, vid)
                            if not adv_obj:
                                adv_obj = VulnerabilityAdvisory(advisory_id=vid)
                                db.add(adv_obj)
                            adv_obj.cve_id = cve_id
                            adv_obj.ghsa_id = ghsa_id
                            adv_obj.ecosystem = pkg_info.get("ecosystem", "unknown")
                            adv_obj.package_name = pkg_info.get("name", "unknown")
                            adv_obj.summary = (payload.get("summary") or payload.get("details") or "")[:600]
                            adv_obj.severity = sev
                            adv_obj.cvss_score = cvss
                            adv_obj.affected_ranges_json = aff.get("ranges") or []
                            adv_obj.fixed_version = _extract_fixed_version(payload)
                            adv_obj.references_json = (payload.get("references") or [])[:8]
                            adv_obj.published_at = payload.get("published")
                            adv_obj.modified_at = payload.get("modified")
                            adv_obj.source = "OSV.dev"
                            adv_obj.raw_payload_json = {"id": vid, "aliases": aliases}
                            adv_obj.cached_at = now
                            cached_map[vid] = adv_obj
                        except Exception as exc:
                            logger.debug("Failed fetching OSV advisory %s: %s", vid, type(exc).__name__)
                            degraded = True

                    await db.flush()

                    for vid, idxs in vuln_ids_needed.items():
                        adv = cached_map.get(vid)
                        if not adv:
                            continue
                        for orig_idx in idxs:
                            matches_by_idx.setdefault(orig_idx, []).append(adv)

        except httpx.TimeoutException:
            return {}, "UNAVAILABLE", "OSV.dev API timed out. Vulnerability status could not be verified."
        except httpx.RequestError:
            return {}, "UNAVAILABLE", "Unable to connect to OSV.dev advisory service. Vulnerability status unavailable."

        return matches_by_idx, ("INCOMPLETE" if degraded else "COMPLETED"), error_msg
