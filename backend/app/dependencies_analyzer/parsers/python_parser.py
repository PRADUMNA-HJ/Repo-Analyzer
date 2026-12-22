"""Static parsers for Python manifests and lockfiles."""
import json
import re
import tomllib
from typing import List
from app.dependencies_analyzer.models import ParsedDependency, build_purl

_REQ_LINE_RE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._\-]*)(?:\[[^\]]+\])?\s*(===|==|~=|>=|<=|>|<|!=)?\s*([^;#\s]+)?")


def parse_requirements_txt(path: str, content: str) -> List[ParsedDependency]:
    out: List[ParsedDependency] = []
    for raw in content.splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", "-", "git+", "http:", "https:")):
            continue
        m = _REQ_LINE_RE.match(line)
        if not m:
            continue
        name, op, ver = m.group(1), m.group(2), m.group(3)
        declared = f"{op or ''}{ver or ''}" if ver else None
        resolved = ver if op in ("==", "===") and ver else None
        out.append(ParsedDependency(
            package_name=name,
            ecosystem="PyPI",
            declared_version=declared,
            resolved_version=resolved,
            version_range=declared if not resolved else None,
            is_direct=True,
            source_manifest=path,
            purl=build_purl("PyPI", name, resolved),
            extraction_confidence="HIGH" if resolved else "MEDIUM",
        ))
    return out


def parse_pyproject_toml(path: str, content: str) -> List[ParsedDependency]:
    try:
        data = tomllib.loads(content)
    except Exception:
        return []
    out: List[ParsedDependency] = []
    # PEP 621 project.dependencies
    for raw in (data.get("project", {}) or {}).get("dependencies", []) or []:
        if not isinstance(raw, str):
            continue
        m = _REQ_LINE_RE.match(raw)
        if m:
            name, op, ver = m.group(1), m.group(2), m.group(3)
            declared = f"{op or ''}{ver or ''}" if ver else None
            resolved = ver if op == "==" and ver else None
            out.append(ParsedDependency(
                package_name=name,
                ecosystem="PyPI",
                declared_version=declared,
                resolved_version=resolved,
                version_range=declared if not resolved else None,
                is_direct=True,
                source_manifest=path,
                purl=build_purl("PyPI", name, resolved),
                extraction_confidence="HIGH" if resolved else "MEDIUM",
            ))
    # Poetry dependencies
    poetry_deps = ((data.get("tool", {}) or {}).get("poetry", {}) or {}).get("dependencies", {}) or {}
    if isinstance(poetry_deps, dict):
        for name, spec in poetry_deps.items():
            if name.lower() == "python":
                continue
            ver_str = spec.get("version") if isinstance(spec, dict) else str(spec)
            exact = ver_str if ver_str and re.match(r"^\d+\.\d+", ver_str) else None
            out.append(ParsedDependency(
                package_name=name,
                ecosystem="PyPI",
                declared_version=ver_str,
                resolved_version=exact,
                version_range=ver_str if not exact else None,
                is_direct=True,
                source_manifest=path,
                purl=build_purl("PyPI", name, exact),
                extraction_confidence="HIGH" if exact else "MEDIUM",
            ))
    return out


def parse_poetry_lock(path: str, content: str, direct_names: set[str]) -> List[ParsedDependency]:
    try:
        data = tomllib.loads(content)
    except Exception:
        return []
    out: List[ParsedDependency] = []
    for pkg in data.get("package", []) or []:
        if not isinstance(pkg, dict):
            continue
        name = pkg.get("name")
        ver = pkg.get("version")
        if name and ver:
            out.append(ParsedDependency(
                package_name=str(name),
                ecosystem="PyPI",
                resolved_version=str(ver),
                is_direct=str(name).lower() in direct_names,
                lockfile_source=path,
                purl=build_purl("PyPI", str(name), str(ver)),
                extraction_confidence="HIGH",
            ))
    return out[:250]


def parse_pipfile_lock(path: str, content: str, direct_names: set[str]) -> List[ParsedDependency]:
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        return []
    out: List[ParsedDependency] = []
    for section in ("default", "develop"):
        pkgs = data.get(section)
        if not isinstance(pkgs, dict):
            continue
        for name, meta in pkgs.items():
            if not isinstance(meta, dict):
                continue
            raw_ver = str(meta.get("version", "")).lstrip("=")
            if raw_ver:
                out.append(ParsedDependency(
                    package_name=name,
                    ecosystem="PyPI",
                    resolved_version=raw_ver,
                    is_direct=name.lower() in direct_names,
                    lockfile_source=path,
                    purl=build_purl("PyPI", name, raw_ver),
                    extraction_confidence="HIGH",
                ))
    return out[:250]
