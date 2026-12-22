"""Python AST-based architecture extractor."""
import ast
import os
from typing import List
from app.architecture.adapters.base import BaseArchitectureAdapter
from app.architecture.graph_models import (
    ExtractedClass,
    ExtractedFileInfo,
    ExtractedFunction,
    ExtractedImport,
    ExtractedRoute,
    RelationshipOrigin,
)

_HTTP_METHODS = {"get", "post", "put", "delete", "patch", "options", "head", "route", "websocket"}
_MODEL_BASE_HINTS = {"Base", "Model", "SQLModel", "DeclarativeBase", "Document"}


def _attr_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = _attr_name(node.value)
        return f"{parent}.{node.attr}" if parent else node.attr
    return ""


def _path_to_module(file_path: str) -> str:
    norm = file_path.replace("\\", "/").lstrip("/")
    if norm.endswith(".py"):
        norm = norm[:-3]
    if norm.endswith("/__init__"):
        norm = norm[:-9]
    return norm.replace("/", ".")


class PythonArchitectureAdapter(BaseArchitectureAdapter):
    language = "Python"

    def supports(self, file_path: str) -> bool:
        return file_path.lower().endswith(".py")

    def extract(self, file_path: str, content: str) -> ExtractedFileInfo:
        info = ExtractedFileInfo(
            file_path=file_path.replace("\\", "/"),
            language=self.language,
            module_name=_path_to_module(file_path),
            parser_mode="AST",
        )
        try:
            tree = ast.parse(content, filename=file_path)
        except SyntaxError as exc:
            info.parse_error = f"SyntaxError at line {exc.lineno}: {exc.msg}"
            return info

        for node in tree.body:
            if isinstance(node, ast.Import):
                for alias in node.names:
                    info.imports.append(ExtractedImport(
                        raw_module=alias.name,
                        is_relative=False,
                        origin=RelationshipOrigin.STATIC_IMPORT,
                        confidence="HIGH",
                    ))
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if node.level > 0:
                    info.imports.append(ExtractedImport(
                        raw_module=mod,
                        is_relative=True,
                        level=node.level,
                        origin=RelationshipOrigin.STATIC_IMPORT,
                        confidence="HIGH",
                    ))
                elif mod:
                    info.imports.append(ExtractedImport(
                        raw_module=mod,
                        is_relative=False,
                        origin=RelationshipOrigin.STATIC_IMPORT,
                        confidence="HIGH",
                    ))

            elif isinstance(node, ast.ClassDef):
                bases = [_attr_name(b) for b in node.bases if _attr_name(b)]
                methods = [
                    item.name for item in node.body
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                ]
                is_model = any(b.split(".")[-1] in _MODEL_BASE_HINTS for b in bases)
                fields: List[str] = []
                if is_model:
                    for item in node.body:
                        if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                            fields.append(item.target.id)
                        elif isinstance(item, ast.Assign):
                            for tgt in item.targets:
                                if isinstance(tgt, ast.Name) and not tgt.id.startswith("_"):
                                    fields.append(tgt.id)

                info.classes.append(ExtractedClass(
                    name=node.name,
                    start_line=node.lineno,
                    end_line=getattr(node, "end_lineno", node.lineno),
                    methods=methods[:25],
                    bases=bases,
                    is_model=is_model,
                    fields=fields[:25],
                    origin=RelationshipOrigin.STATIC_AST,
                ))

            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                params = [a.arg for a in node.args.args if a.arg not in ("self", "cls")]
                calls = []
                for child in ast.walk(node):
                    if isinstance(child, ast.Call):
                        cname = ""
                        if isinstance(child.func, ast.Name):
                            cname = child.func.id
                        elif isinstance(child.func, ast.Attribute):
                            cname = child.func.attr
                        if cname and cname not in calls:
                            calls.append(cname)
                        if len(calls) >= 20:
                            break

                info.functions.append(ExtractedFunction(
                    name=node.name,
                    start_line=node.lineno,
                    end_line=getattr(node, "end_lineno", node.lineno),
                    params=params[:12],
                    calls=calls,
                    origin=RelationshipOrigin.STATIC_AST,
                ))

                # Detect FastAPI / Flask routes on decorators
                for dec in node.decorator_list:
                    if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute):
                        method = dec.func.attr.lower()
                        if method in _HTTP_METHODS:
                            route_path = "/"
                            if dec.args and isinstance(dec.args[0], ast.Constant) and isinstance(dec.args[0].value, str):
                                route_path = dec.args[0].value
                            owner_name = _attr_name(dec.func.value).lower()
                            framework = "Flask" if method == "route" else (
                                "FastAPI" if any(k in owner_name for k in ("router", "app", "api")) else "Python Web"
                            )
                            info.routes.append(ExtractedRoute(
                                method=method.upper() if method != "route" else "ROUTE",
                                path=route_path,
                                handler=node.name,
                                start_line=node.lineno,
                                framework=framework,
                                origin=RelationshipOrigin.FRAMEWORK_PATTERN,
                                confidence="HIGH",
                            ))

        return info
