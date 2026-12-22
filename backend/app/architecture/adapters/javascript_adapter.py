"""JavaScript / TypeScript structured regex architecture adapter."""
import os
import re
from app.architecture.adapters.base import BaseArchitectureAdapter
from app.architecture.graph_models import (
    ExtractedClass,
    ExtractedFileInfo,
    ExtractedFunction,
    ExtractedImport,
    ExtractedRoute,
    RelationshipOrigin,
)

_ES_IMPORT_RE = re.compile(r"""^\s*import\s+(?:[\s\S]*?\s+from\s+)?['"]([^'"]+)['"]""", re.MULTILINE)
_REQUIRE_RE = re.compile(r"""\brequire\s*\(\s*['"]([^'"]+)['"]\s*\)""")
_CLASS_RE = re.compile(r"""^\s*(?:export\s+(?:default\s+)?)?class\s+([A-Za-z_][A-Za-z0-9_]*)(?:\s+extends\s+([A-Za-z_][A-Za-z0-9_\.]*))?""", re.MULTILINE)
_FN_RE = re.compile(
    r"""^\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?function\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(([^)]*)\)|^\s*(?:export\s+)?const\s+([A-Za-z_][A-Za-z0-9_]*)\s*(?::[^=]+)?=\s*(?:async\s*)?(?:\(([^)]*)\)|[A-Za-z_][A-Za-z0-9_]*)\s*=>""",
    re.MULTILINE,
)
_EXPRESS_ROUTE_RE = re.compile(
    r"""\b(app|router)\.(get|post|put|delete|patch)\s*\(\s*['"]([^'"]+)['"]""",
    re.IGNORECASE,
)


class JavaScriptArchitectureAdapter(BaseArchitectureAdapter):
    language = "JavaScript/TypeScript"

    def supports(self, file_path: str) -> bool:
        return file_path.lower().endswith((".js", ".jsx", ".ts", ".tsx"))

    def extract(self, file_path: str, content: str) -> ExtractedFileInfo:
        norm = file_path.replace("\\", "/")
        is_ts = norm.lower().endswith((".ts", ".tsx"))
        lang = "TypeScript" if is_ts else "JavaScript"
        mod = os.path.splitext(norm)[0].replace("/", ".")
        info = ExtractedFileInfo(
            file_path=norm,
            language=lang,
            module_name=mod,
            parser_mode="REGEX_HEURISTIC",
        )

        seen_imports = set()
        for match in _ES_IMPORT_RE.finditer(content):
            spec = match.group(1).strip()
            if spec and spec not in seen_imports:
                seen_imports.add(spec)
                info.imports.append(ExtractedImport(
                    raw_module=spec,
                    is_relative=spec.startswith("."),
                    origin=RelationshipOrigin.STATIC_IMPORT,
                    confidence="HIGH",
                ))
        for match in _REQUIRE_RE.finditer(content):
            spec = match.group(1).strip()
            if spec and spec not in seen_imports:
                seen_imports.add(spec)
                info.imports.append(ExtractedImport(
                    raw_module=spec,
                    is_relative=spec.startswith("."),
                    origin=RelationshipOrigin.STATIC_IMPORT,
                    confidence="MEDIUM",
                ))

        for match in _CLASS_RE.finditer(content):
            ln = content[:match.start()].count("\n") + 1
            bases = [match.group(2)] if match.group(2) else []
            info.classes.append(ExtractedClass(
                name=match.group(1),
                start_line=ln,
                bases=bases,
                origin=RelationshipOrigin.REGEX_HEURISTIC,
            ))

        seen_fns = set()
        for match in _FN_RE.finditer(content):
            name = match.group(1) or match.group(3)
            if not name or name in seen_fns:
                continue
            seen_fns.add(name)
            raw_params = (match.group(2) or match.group(4) or "").strip()
            params = [p.split(":")[0].split("=")[0].strip() for p in raw_params.split(",") if p.strip()]
            ln = content[:match.start()].count("\n") + 1
            info.functions.append(ExtractedFunction(
                name=name,
                start_line=ln,
                params=params[:10],
                origin=RelationshipOrigin.REGEX_HEURISTIC,
            ))

        for match in _EXPRESS_ROUTE_RE.finditer(content):
            ln = content[:match.start()].count("\n") + 1
            info.routes.append(ExtractedRoute(
                method=match.group(2).upper(),
                path=match.group(3),
                handler=f"{match.group(1)}.{match.group(2)}",
                start_line=ln,
                framework="Express",
                origin=RelationshipOrigin.FRAMEWORK_PATTERN,
                confidence="MEDIUM",
            ))

        return info
