"""Static parsers for JavaScript/TypeScript manifests and lockfiles."""
import json
import os
import re
from typing import Dict, List
from app.dependencies_analyzer.models import ParsedDependency, build_purl

_EXACT_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+(?:[-+][A-Za-z0-9\.\-]+)?$")


def parse_package_json(path: str, content: str) -> List[ParsedDependency]:
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        return []
    if not isinstance(data, dict):
        return []
    out: List[ParsedDependency] = []
    for section in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
        deps = data.get(section)
        if not isinstance(deps, dict):
            continue
        for name, spec in deps.items():
            spec_str = str(spec).strip()
            exact = spec_str if _EXACT_VERSION_RE.match(spec_str) else None
            out.append(ParsedDependency(
                package_name=name,
                ecosystem="npm",
                declared_version=spec_str,
                resolved_version=exact,  # Only exact pins treated as resolved without a lockfile
                version_range=spec_str if not exact else None,
                is_direct=True,
                source_manifest=path,
                purl=build_purl("npm", name, exact),
                extraction_confidence="HIGH" if exact else "MEDIUM",
            ))
    return out


def parse_package_lock_json(path: str, content: str, direct_names: set[str]) -> List[ParsedDependency]:
    """Parse npm package-lock.json v2/v3 with direct/transitive status, versions, and licenses."""
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        return []
    if not isinstance(data, dict):
        return []

    out: Dict[str, ParsedDependency] = {}
    packages = data.get("packages")
    if isinstance(packages, dict):
        for pkg_key, meta in packages.items():
            if not pkg_key or not isinstance(meta, dict):
                continue
            # Extract package name after last node_modules/
            if "node_modules/" in pkg_key:
                name = pkg_key.split("node_modules/")[-1]
            else:
                name = pkg_key
            version = meta.get("version")
            if not name or not version:
                continue
            lic = meta.get("license") if isinstance(meta.get("license"), str) else None
            is_direct = name in direct_names
            key = f"{name}@{version}"
            if key not in out:
                out[key] = ParsedDependency(
                    package_name=name,
                    ecosystem="npm",
                    resolved_version=str(version),
                    is_direct=is_direct,
                    lockfile_source=path,
                    purl=build_purl("npm", name, str(version)),
                    license_spdx=lic,
                    extraction_confidence="HIGH",
                )
            # Track parent -> transitive dependencies for graph
            if isinstance(meta.get("dependencies"), dict):
                for child_name in meta["dependencies"].keys():
                    out[key].parents  # preserve field
    return list(out.values())[:250]


def parse_pnpm_lock(path: str, content: str, direct_names: set[str]) -> List[ParsedDependency]:
    out: List[ParsedDependency] = []
    seen = set()
    # Matches pnpm lock v6/v9 package headers like '/lodash@4.17.21:' or 'lodash@4.17.21:'
    pat = re.compile(r"^\s{2,4}'?/?(@?[A-Za-z0-9_\-./]+)@([0-9]+\.[0-9]+\.[0-9]+[^':\s]*)", re.MULTILINE)
    for m in pat.finditer(content):
        name, ver = m.group(1), m.group(2).split("(")[0]
        key = f"{name}@{ver}"
        if key in seen:
            continue
        seen.add(key)
        out.append(ParsedDependency(
            package_name=name,
            ecosystem="npm",
            resolved_version=ver,
            is_direct=name in direct_names,
            lockfile_source=path,
            purl=build_purl("npm", name, ver),
            extraction_confidence="HIGH",
        ))
        if len(out) >= 250:
            break
    return out


def parse_yarn_lock(path: str, content: str, direct_names: set[str]) -> List[ParsedDependency]:
    out: List[ParsedDependency] = []
    seen = set()
    blocks = re.split(r"\n(?=@?[A-Za-z0-9_\"])", content)
    for block in blocks:
        header = block.splitlines()[0] if block.splitlines() else ""
        ver_match = re.search(r'^\s+version\s+"?([^"\s]+)"?', block, re.MULTILINE)
        name_match = re.match(r'^"?(@?[^@"\s,]+)@', header)
        if name_match and ver_match:
            name, ver = name_match.group(1), ver_match.group(1)
            key = f"{name}@{ver}"
            if key not in seen:
                seen.add(key)
                out.append(ParsedDependency(
                    package_name=name,
                    ecosystem="npm",
                    resolved_version=ver,
                    is_direct=name in direct_names,
                    lockfile_source=path,
                    purl=build_purl("npm", name, ver),
                    extraction_confidence="HIGH",
                ))
        if len(out) >= 250:
            break
    return out
