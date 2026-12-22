"""Static parsers for Maven, Gradle, Go, Rust, and C++ dependency files."""
import json
import re
import tomllib
import xml.etree.ElementTree as ET
from typing import List
from app.dependencies_analyzer.models import ParsedDependency, build_purl


def parse_pom_xml(path: str, content: str) -> List[ParsedDependency]:
    try:
        root = ET.fromstring(content)
    except ET.ParseError:
        return []
    ns = ""
    if root.tag.startswith("{"):
        ns = root.tag.split("}")[0] + "}"
    out: List[ParsedDependency] = []
    for dep in root.findall(f".//{ns}dependency"):
        g = dep.find(f"{ns}groupId")
        a = dep.find(f"{ns}artifactId")
        v = dep.find(f"{ns}version")
        if g is not None and a is not None and g.text and a.text:
            name = f"{g.text.strip()}:{a.text.strip()}"
            ver = v.text.strip() if v is not None and v.text and not v.text.strip().startswith("$") else None
            out.append(ParsedDependency(
                package_name=name,
                ecosystem="Maven",
                declared_version=v.text.strip() if v is not None and v.text else None,
                resolved_version=ver,
                is_direct=True,
                source_manifest=path,
                purl=build_purl("Maven", name, ver),
                extraction_confidence="HIGH" if ver else "MEDIUM",
            ))
    return out[:200]


def parse_gradle(path: str, content: str) -> List[ParsedDependency]:
    pat = re.compile(r"""(?:implementation|api|compileOnly|runtimeOnly|testImplementation)\s*\(?\s*['"]([^:'"]+):([^:'"]+):([^'"\s]+)['"]""")
    out: List[ParsedDependency] = []
    seen = set()
    for m in pat.finditer(content):
        name = f"{m.group(1)}:{m.group(2)}"
        ver = m.group(3)
        if name in seen:
            continue
        seen.add(name)
        out.append(ParsedDependency(
            package_name=name,
            ecosystem="Maven",
            declared_version=ver,
            resolved_version=ver if not ver.startswith("$") else None,
            is_direct=True,
            source_manifest=path,
            purl=build_purl("Maven", name, ver if not ver.startswith("$") else None),
            extraction_confidence="MEDIUM",
        ))
    return out


def parse_go_mod(path: str, content: str) -> List[ParsedDependency]:
    out: List[ParsedDependency] = []
    in_block = False
    for raw in content.splitlines():
        line = raw.strip()
        if line.startswith("require ("):
            in_block = True
            continue
        if in_block and line == ")":
            in_block = False
            continue
        if line.startswith("require ") and not in_block:
            parts = line[len("require "):].split()
        elif in_block and line and not line.startswith("//"):
            parts = line.split()
        else:
            continue
        if len(parts) >= 2:
            mod, ver = parts[0], parts[1]
            is_indirect = "// indirect" in raw
            out.append(ParsedDependency(
                package_name=mod,
                ecosystem="Go",
                declared_version=ver,
                resolved_version=ver,
                is_direct=not is_indirect,
                source_manifest=path,
                purl=build_purl("Go", mod, ver),
                extraction_confidence="HIGH",
            ))
    return out[:200]


def parse_cargo_toml(path: str, content: str) -> List[ParsedDependency]:
    try:
        data = tomllib.loads(content)
    except Exception:
        return []
    out: List[ParsedDependency] = []
    for section in ("dependencies", "dev-dependencies", "build-dependencies"):
        deps = data.get(section)
        if not isinstance(deps, dict):
            continue
        for name, spec in deps.items():
            ver = spec.get("version") if isinstance(spec, dict) else str(spec)
            exact = ver if ver and re.match(r"^\d+\.\d+\.\d+$", ver) else None
            out.append(ParsedDependency(
                package_name=name,
                ecosystem="crates.io",
                declared_version=ver,
                resolved_version=exact,
                version_range=ver if not exact else None,
                is_direct=True,
                source_manifest=path,
                purl=build_purl("crates.io", name, exact),
                extraction_confidence="HIGH" if exact else "MEDIUM",
            ))
    return out


def parse_cargo_lock(path: str, content: str, direct_names: set[str]) -> List[ParsedDependency]:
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
                ecosystem="crates.io",
                resolved_version=str(ver),
                is_direct=str(name).lower() in direct_names,
                lockfile_source=path,
                purl=build_purl("crates.io", str(name), str(ver)),
                extraction_confidence="HIGH",
            ))
    return out[:250]


def parse_conanfile_txt(path: str, content: str) -> List[ParsedDependency]:
    out: List[ParsedDependency] = []
    in_req = False
    for raw in content.splitlines():
        line = raw.strip()
        if line.startswith("["):
            in_req = line.lower() == "[requires]"
            continue
        if in_req and "/" in line and not line.startswith("#"):
            name, ver = line.split("/", 1)
            ver = ver.split("@")[0].strip()
            out.append(ParsedDependency(
                package_name=name.strip(),
                ecosystem="Conan",
                declared_version=ver,
                resolved_version=ver if re.match(r"^\d", ver) else None,
                is_direct=True,
                source_manifest=path,
                purl=build_purl("Conan", name.strip(), ver),
                extraction_confidence="MEDIUM",
            ))
    return out


def parse_vcpkg_json(path: str, content: str) -> List[ParsedDependency]:
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        return []
    out: List[ParsedDependency] = []
    for dep in data.get("dependencies", []) or []:
        if isinstance(dep, str):
            out.append(ParsedDependency(
                package_name=dep, ecosystem="vcpkg", is_direct=True,
                source_manifest=path, purl=build_purl("vcpkg", dep), extraction_confidence="MEDIUM",
            ))
        elif isinstance(dep, dict) and dep.get("name"):
            ver = dep.get("version>=")
            out.append(ParsedDependency(
                package_name=dep["name"], ecosystem="vcpkg", declared_version=ver,
                version_range=f">={ver}" if ver else None, is_direct=True,
                source_manifest=path, purl=build_purl("vcpkg", dep["name"]), extraction_confidence="MEDIUM",
            ))
    return out
