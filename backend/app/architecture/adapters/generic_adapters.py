"""Structured heuristic adapters for Java, Go, Rust, and C/C++."""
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


class JavaArchitectureAdapter(BaseArchitectureAdapter):
    language = "Java"
    _IMPORT_RE = re.compile(r"^\s*import\s+(?:static\s+)?([A-Za-z0-9_\.\*]+);", re.MULTILINE)
    _CLASS_RE = re.compile(r"\b(?:class|interface|record|enum)\s+([A-Za-z_][A-Za-z0-9_]*)(?:\s+extends\s+([A-Za-z_][A-Za-z0-9_]*))?")
    _SPRING_ROUTE_RE = re.compile(r"""@(Get|Post|Put|Delete|Patch|Request)Mapping\s*\(\s*(?:value\s*=\s*)?['"]([^'"]+)['"]""")

    def supports(self, file_path: str) -> bool:
        return file_path.lower().endswith(".java")

    def extract(self, file_path: str, content: str) -> ExtractedFileInfo:
        norm = file_path.replace("\\", "/")
        info = ExtractedFileInfo(norm, self.language, os.path.splitext(norm)[0].replace("/", "."), parser_mode="REGEX_HEURISTIC")
        for m in self._IMPORT_RE.finditer(content):
            info.imports.append(ExtractedImport(m.group(1), origin=RelationshipOrigin.STATIC_IMPORT, confidence="MEDIUM"))
        for m in self._CLASS_RE.finditer(content):
            ln = content[:m.start()].count("\n") + 1
            bases = [m.group(2)] if m.group(2) else []
            info.classes.append(ExtractedClass(m.group(1), ln, bases=bases, origin=RelationshipOrigin.REGEX_HEURISTIC))
        for m in self._SPRING_ROUTE_RE.finditer(content):
            ln = content[:m.start()].count("\n") + 1
            info.routes.append(ExtractedRoute(m.group(1).upper(), m.group(2), "spring_handler", ln, "Spring", confidence="MEDIUM"))
        return info


class GoArchitectureAdapter(BaseArchitectureAdapter):
    language = "Go"
    _IMPORT_RE = re.compile(r'^\s*(?:import\s+)?"([^"]+)"', re.MULTILINE)
    _FUNC_RE = re.compile(r"^\s*func\s+(?:\([^)]*\)\s*)?([A-Za-z_][A-Za-z0-9_]*)\s*\(", re.MULTILINE)
    _STRUCT_RE = re.compile(r"^\s*type\s+([A-Za-z_][A-Za-z0-9_]*)\s+struct\b", re.MULTILINE)

    def supports(self, file_path: str) -> bool:
        return file_path.lower().endswith(".go")

    def extract(self, file_path: str, content: str) -> ExtractedFileInfo:
        norm = file_path.replace("\\", "/")
        info = ExtractedFileInfo(norm, self.language, os.path.splitext(norm)[0].replace("/", "."), parser_mode="REGEX_HEURISTIC")
        for m in self._IMPORT_RE.finditer(content):
            info.imports.append(ExtractedImport(m.group(1), origin=RelationshipOrigin.STATIC_IMPORT, confidence="MEDIUM"))
        for m in self._STRUCT_RE.finditer(content):
            ln = content[:m.start()].count("\n") + 1
            info.classes.append(ExtractedClass(m.group(1), ln, origin=RelationshipOrigin.REGEX_HEURISTIC))
        for m in self._FUNC_RE.finditer(content):
            ln = content[:m.start()].count("\n") + 1
            info.functions.append(ExtractedFunction(m.group(1), ln, origin=RelationshipOrigin.REGEX_HEURISTIC))
        return info


class RustArchitectureAdapter(BaseArchitectureAdapter):
    language = "Rust"
    _USE_RE = re.compile(r"^\s*use\s+([A-Za-z0-9_:]+)", re.MULTILINE)
    _STRUCT_RE = re.compile(r"^\s*(?:pub\s+)?(?:struct|enum|trait)\s+([A-Za-z_][A-Za-z0-9_]*)", re.MULTILINE)
    _FN_RE = re.compile(r"^\s*(?:pub\s+)?(?:async\s+)?fn\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(", re.MULTILINE)

    def supports(self, file_path: str) -> bool:
        return file_path.lower().endswith(".rs")

    def extract(self, file_path: str, content: str) -> ExtractedFileInfo:
        norm = file_path.replace("\\", "/")
        info = ExtractedFileInfo(norm, self.language, os.path.splitext(norm)[0].replace("/", "."), parser_mode="REGEX_HEURISTIC")
        for m in self._USE_RE.finditer(content):
            mod = m.group(1)
            info.imports.append(ExtractedImport(mod, is_relative=mod.startswith(("crate::", "super::", "self::")), origin=RelationshipOrigin.STATIC_IMPORT, confidence="MEDIUM"))
        for m in self._STRUCT_RE.finditer(content):
            ln = content[:m.start()].count("\n") + 1
            info.classes.append(ExtractedClass(m.group(1), ln, origin=RelationshipOrigin.REGEX_HEURISTIC))
        for m in self._FN_RE.finditer(content):
            ln = content[:m.start()].count("\n") + 1
            info.functions.append(ExtractedFunction(m.group(1), ln, origin=RelationshipOrigin.REGEX_HEURISTIC))
        return info


class CppArchitectureAdapter(BaseArchitectureAdapter):
    language = "C/C++"
    _INCLUDE_RE = re.compile(r'^\s*#include\s*([<"][^>"]+[>"])', re.MULTILINE)
    _CLASS_RE = re.compile(r"^\s*(?:class|struct)\s+([A-Za-z_][A-Za-z0-9_]*)\s*(?::\s*(?:public|private|protected)\s+([A-Za-z_][A-Za-z0-9_:]*))?", re.MULTILINE)

    def supports(self, file_path: str) -> bool:
        return file_path.lower().endswith((".c", ".cpp", ".cc", ".cxx", ".h", ".hpp"))

    def extract(self, file_path: str, content: str) -> ExtractedFileInfo:
        norm = file_path.replace("\\", "/")
        info = ExtractedFileInfo(norm, self.language, os.path.splitext(norm)[0].replace("/", "."), parser_mode="REGEX_HEURISTIC")
        for m in self._INCLUDE_RE.finditer(content):
            raw = m.group(1)
            is_local = raw.startswith('"')
            info.imports.append(ExtractedImport(raw.strip('<>"'), is_relative=is_local, origin=RelationshipOrigin.STATIC_IMPORT, confidence="MEDIUM"))
        for m in self._CLASS_RE.finditer(content):
            ln = content[:m.start()].count("\n") + 1
            bases = [m.group(2)] if m.group(2) else []
            info.classes.append(ExtractedClass(m.group(1), ln, bases=bases, origin=RelationshipOrigin.REGEX_HEURISTIC))
        return info
