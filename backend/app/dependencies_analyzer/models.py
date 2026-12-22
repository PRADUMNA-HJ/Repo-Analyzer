"""Data structures for static manifest and lockfile dependency extraction."""
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class ParsedDependency:
    package_name: str
    ecosystem: str  # npm | PyPI | Maven | Go | crates.io | Conan | vcpkg
    declared_version: Optional[str] = None
    resolved_version: Optional[str] = None
    version_range: Optional[str] = None
    is_direct: bool = True
    source_manifest: Optional[str] = None
    lockfile_source: Optional[str] = None
    purl: Optional[str] = None
    license_spdx: Optional[str] = None
    extraction_confidence: str = "HIGH"
    parents: List[str] = field(default_factory=list)


def build_purl(ecosystem: str, name: str, version: Optional[str] = None) -> Optional[str]:
    eco_map = {
        "npm": "npm",
        "PyPI": "pypi",
        "Maven": "maven",
        "Go": "golang",
        "crates.io": "cargo",
        "Conan": "conan",
        "vcpkg": "vcpkg",
    }
    p_type = eco_map.get(ecosystem)
    if not p_type or not name:
        return None
    base = f"pkg:{p_type}/{name.lower()}"
    return f"{base}@{version}" if version else base
