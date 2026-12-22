"""Builds normalized, deduplicated, size-bounded architecture graphs."""
from collections import defaultdict
import os
import posixpath
from typing import Any, Dict, List, Optional, Set, Tuple

from app.architecture.graph_models import (
    ArchEdge,
    ArchNode,
    EdgeType,
    ExtractedFileInfo,
    NodeType,
    RelationshipOrigin,
)
from app.core.config import settings

_NODE_PRIORITY: Dict[str, int] = {
    NodeType.PROJECT.value: 0,
    NodeType.API_ROUTE.value: 1,
    NodeType.DATABASE_MODEL.value: 1,
    NodeType.CLASS.value: 2,
    NodeType.FILE.value: 3,
    NodeType.MODULE.value: 3,
    NodeType.DIRECTORY.value: 4,
    NodeType.FUNCTION.value: 5,
    NodeType.EXTERNAL_PACKAGE.value: 6,
}


def _normalize(path: str) -> str:
    return path.replace("\\", "/").lstrip("/")


def _resolve_import_to_file(
    source_path: str,
    raw_module: str,
    is_relative: bool,
    level: int,
    file_index: Dict[str, str],
    py_module_index: Dict[str, str],
) -> Optional[str]:
    """Attempt to resolve a static import specifier to a known repository file path."""
    src_dir = posixpath.dirname(_normalize(source_path))

    # Relative Python or JS/TS imports
    if is_relative:
        if source_path.lower().endswith(".py"):
            base_dir = src_dir
            for _ in range(max(0, level - 1)):
                base_dir = posixpath.dirname(base_dir)
            rel_mod = raw_module.replace(".", "/")
            candidate_base = posixpath.normpath(posixpath.join(base_dir, rel_mod)) if rel_mod else base_dir
            for cand in (f"{candidate_base}.py", f"{candidate_base}/__init__.py"):
                cand_norm = _normalize(cand).lower()
                if cand_norm in file_index:
                    return file_index[cand_norm]
        else:
            joined = posixpath.normpath(posixpath.join(src_dir, raw_module))
            for ext in ("", ".ts", ".tsx", ".js", ".jsx", "/index.ts", "/index.tsx", "/index.js", "/index.jsx"):
                cand_norm = _normalize(f"{joined}{ext}").lower()
                if cand_norm in file_index:
                    return file_index[cand_norm]
        return None

    # Non-relative Python imports (exact or suffix match on repo module map)
    if source_path.lower().endswith(".py"):
        mod_lower = raw_module.lower()
        if mod_lower in py_module_index:
            return py_module_index[mod_lower]
        # Handle monorepo sub-roots such as backend/app/... imported as app/...
        for mod_key, path_val in py_module_index.items():
            if mod_key.endswith(f".{mod_lower}"):
                return path_val
    return None


class GraphBuilder:
    """Assembles normalized architecture graphs with stable IDs and bounded size."""

    def __init__(
        self,
        max_nodes: Optional[int] = None,
        max_edges: Optional[int] = None,
    ) -> None:
        self.max_nodes = max_nodes or settings.MAX_GRAPH_NODES
        self.max_edges = max_edges or settings.MAX_GRAPH_EDGES

    def build(
        self,
        repository_name: str,
        tree_paths: List[str],
        extracted_files: List[ExtractedFileInfo],
    ) -> Dict[str, Any]:
        nodes: Dict[str, ArchNode] = {}
        edges: Dict[str, ArchEdge] = {}

        def add_node(node: ArchNode) -> None:
            if node.id not in nodes:
                nodes[node.id] = node

        def add_edge(edge: ArchEdge) -> None:
            if edge.source == edge.target:
                return
            key = edge.key()
            if key not in edges:
                edges[key] = edge

        project_id = f"project:{repository_name.lower()}"
        add_node(ArchNode(
            id=project_id,
            type=NodeType.PROJECT,
            label=repository_name,
            metadata={"total_tree_files": len(tree_paths), "parsed_files": len(extracted_files)},
        ))

        # Build fast lookup maps for static import resolution
        norm_tree = [_normalize(p) for p in tree_paths if p]
        file_index: Dict[str, str] = {p.lower(): p for p in norm_tree}
        py_module_index: Dict[str, str] = {}
        for p in norm_tree:
            if p.lower().endswith(".py"):
                m = p[:-3]
                if m.endswith("/__init__"):
                    m = m[:-9]
                py_module_index[m.replace("/", ".").lower()] = p

        # Add directory and file tree nodes for all extracted files + key tree files (capped)
        extracted_map: Dict[str, ExtractedFileInfo] = {ef.file_path: ef for ef in extracted_files}
        tree_subset = list(extracted_map.keys())
        for p in norm_tree:
            if p not in extracted_map and len(tree_subset) < 80:
                if p.lower().endswith((".py", ".ts", ".tsx", ".js", ".jsx", ".java", ".go", ".rs", ".cpp", ".c", ".h", ".sql")):
                    tree_subset.append(p)

        for path in tree_subset:
            parts = path.split("/")
            parent_id = project_id
            for i in range(len(parts) - 1):
                dir_path = "/".join(parts[:i + 1])
                dir_id = f"dir:{dir_path}"
                add_node(ArchNode(
                    id=dir_id,
                    type=NodeType.DIRECTORY,
                    label=parts[i],
                    file_path=dir_path,
                    metadata={"depth": i + 1},
                ))
                add_edge(ArchEdge(
                    source=parent_id,
                    target=dir_id,
                    type=EdgeType.CONTAINS,
                    confidence="HIGH",
                    relationship_origin=RelationshipOrigin.TREE_STRUCTURE,
                ))
                parent_id = dir_id

            ef = extracted_map.get(path)
            file_id = f"file:{path}"
            add_node(ArchNode(
                id=file_id,
                type=NodeType.FILE,
                label=os.path.basename(path),
                file_path=path,
                language=ef.language if ef else None,
                metadata={
                    "module_name": ef.module_name if ef else None,
                    "parser_mode": ef.parser_mode if ef else "TREE_ONLY",
                    "class_count": len(ef.classes) if ef else 0,
                    "function_count": len(ef.functions) if ef else 0,
                    "route_count": len(ef.routes) if ef else 0,
                    "parse_error": ef.parse_error if ef else None,
                },
            ))
            add_edge(ArchEdge(
                source=parent_id,
                target=file_id,
                type=EdgeType.CONTAINS,
                confidence="HIGH",
                relationship_origin=RelationshipOrigin.TREE_STRUCTURE,
            ))

        # Index classes & models globally for inheritance & mapping hints
        class_nodes_by_name: Dict[str, str] = {}
        model_nodes_by_name: Dict[str, str] = {}

        for ef in extracted_files:
            file_id = f"file:{ef.file_path}"

            # Classes / Database Models
            for cls in ef.classes:
                node_type = NodeType.DATABASE_MODEL if cls.is_model else NodeType.CLASS
                prefix = "model" if cls.is_model else "class"
                cls_id = f"{prefix}:{ef.file_path}:{cls.name}"
                class_nodes_by_name[cls.name] = cls_id
                if cls.is_model:
                    model_nodes_by_name[cls.name] = cls_id

                add_node(ArchNode(
                    id=cls_id,
                    type=node_type,
                    label=cls.name,
                    file_path=ef.file_path,
                    language=ef.language,
                    start_line=cls.start_line,
                    end_line=cls.end_line,
                    metadata={
                        "methods": cls.methods,
                        "bases": cls.bases,
                        "fields": cls.fields,
                        "parser_mode": ef.parser_mode,
                    },
                ))
                add_edge(ArchEdge(
                    source=file_id,
                    target=cls_id,
                    type=EdgeType.DEFINES,
                    confidence="HIGH" if ef.parser_mode == "AST" else "MEDIUM",
                    relationship_origin=cls.origin,
                ))

            # Functions
            for fn in ef.functions[:12]:
                fn_id = f"fn:{ef.file_path}:{fn.name}"
                add_node(ArchNode(
                    id=fn_id,
                    type=NodeType.FUNCTION,
                    label=f"{fn.name}()",
                    file_path=ef.file_path,
                    language=ef.language,
                    start_line=fn.start_line,
                    end_line=fn.end_line,
                    metadata={"params": fn.params, "calls": fn.calls[:10], "parser_mode": ef.parser_mode},
                ))
                add_edge(ArchEdge(
                    source=file_id,
                    target=fn_id,
                    type=EdgeType.DEFINES,
                    confidence="HIGH" if ef.parser_mode == "AST" else "MEDIUM",
                    relationship_origin=fn.origin,
                ))

            # API Routes
            for route in ef.routes:
                route_id = f"route:{ef.file_path}:{route.method}:{route.path}"
                add_node(ArchNode(
                    id=route_id,
                    type=NodeType.API_ROUTE,
                    label=f"{route.method} {route.path}",
                    file_path=ef.file_path,
                    language=ef.language,
                    start_line=route.start_line,
                    metadata={
                        "method": route.method,
                        "path": route.path,
                        "handler": route.handler,
                        "framework": route.framework,
                    },
                ))
                add_edge(ArchEdge(
                    source=file_id,
                    target=route_id,
                    type=EdgeType.EXPOSES_ROUTE,
                    confidence=route.confidence,
                    relationship_origin=route.origin,
                ))

        # Second pass: cross-node relationships (IMPORTS, INHERITS, CALLS, MAPS_TO_MODEL)
        for ef in extracted_files:
            file_id = f"file:{ef.file_path}"

            for imp in ef.imports:
                resolved = _resolve_import_to_file(
                    ef.file_path, imp.raw_module, imp.is_relative, imp.level, file_index, py_module_index
                )
                if resolved:
                    target_id = f"file:{resolved}"
                    if target_id not in nodes:
                        add_node(ArchNode(
                            id=target_id,
                            type=NodeType.FILE,
                            label=os.path.basename(resolved),
                            file_path=resolved,
                            metadata={"parser_mode": "TREE_ONLY"},
                        ))
                    add_edge(ArchEdge(
                        source=file_id,
                        target=target_id,
                        type=EdgeType.IMPORTS,
                        confidence=imp.confidence,
                        relationship_origin=imp.origin,
                        metadata={"raw_module": imp.raw_module, "internal": True},
                    ))
                else:
                    pkg_root = imp.raw_module.split("/")[0].split(".")[0].split("::")[0]
                    if pkg_root and not pkg_root.startswith("."):
                        ext_id = f"ext:{pkg_root.lower()}"
                        add_node(ArchNode(
                            id=ext_id,
                            type=NodeType.EXTERNAL_PACKAGE,
                            label=pkg_root,
                            metadata={"external": True},
                        ))
                        add_edge(ArchEdge(
                            source=file_id,
                            target=ext_id,
                            type=EdgeType.USES,
                            confidence="MEDIUM",
                            relationship_origin=imp.origin,
                            metadata={"raw_module": imp.raw_module, "internal": False},
                        ))

            # Inheritance links
            for cls in ef.classes:
                prefix = "model" if cls.is_model else "class"
                cls_id = f"{prefix}:{ef.file_path}:{cls.name}"
                for base in cls.bases:
                    base_short = base.split(".")[-1]
                    if base_short in class_nodes_by_name and class_nodes_by_name[base_short] != cls_id:
                        add_edge(ArchEdge(
                            source=cls_id,
                            target=class_nodes_by_name[base_short],
                            type=EdgeType.INHERITS,
                            confidence="HIGH" if ef.parser_mode == "AST" else "MEDIUM",
                            relationship_origin=cls.origin,
                        ))

            # Heuristic route -> model links based on shared handler calls
            fn_calls_by_name = {fn.name: fn.calls for fn in ef.functions}
            for route in ef.routes:
                route_id = f"route:{ef.file_path}:{route.method}:{route.path}"
                calls = fn_calls_by_name.get(route.handler, [])
                for c_name in calls:
                    if c_name in model_nodes_by_name:
                        add_edge(ArchEdge(
                            source=route_id,
                            target=model_nodes_by_name[c_name],
                            type=EdgeType.MAPS_TO_MODEL,
                            confidence="LOW",
                            relationship_origin=RelationshipOrigin.INFERRED,
                            metadata={"inferred_from_call": c_name},
                        ))

            # Function call links to known internal functions
            local_fns = {fn.name: f"fn:{ef.file_path}:{fn.name}" for fn in ef.functions[:12]}
            for fn in ef.functions[:12]:
                src_fn_id = f"fn:{ef.file_path}:{fn.name}"
                for c_name in fn.calls:
                    if c_name in local_fns and local_fns[c_name] != src_fn_id:
                        add_edge(ArchEdge(
                            source=src_fn_id,
                            target=local_fns[c_name],
                            type=EdgeType.CALLS,
                            confidence="MEDIUM",
                            relationship_origin=RelationshipOrigin.STATIC_AST,
                        ))

        # Apply configurable graph size bounds with priority preservation
        truncated = False
        raw_node_count = len(nodes)
        raw_edge_count = len(edges)

        if len(nodes) > self.max_nodes:
            truncated = True
            sorted_nodes = sorted(
                nodes.values(),
                key=lambda n: (_NODE_PRIORITY.get(n.type.value, 9), n.id),
            )
            kept_nodes = {n.id: n for n in sorted_nodes[:self.max_nodes]}
        else:
            kept_nodes = nodes

        kept_edges = [
            e for e in edges.values()
            if e.source in kept_nodes and e.target in kept_nodes
        ]
        if len(kept_edges) > self.max_edges:
            truncated = True
            kept_edges = kept_edges[:self.max_edges]

        nodes_out = [n.to_dict() for n in kept_nodes.values()]
        edges_out = [e.to_dict() for e in kept_edges]

        node_counts: Dict[str, int] = defaultdict(int)
        for n in nodes_out:
            node_counts[n["type"]] += 1

        edge_counts: Dict[str, int] = defaultdict(int)
        for e in edges_out:
            edge_counts[e["type"]] += 1

        # Compute genuinely available visualization layers
        available_layers: List[str] = ["structure"]
        if edge_counts.get(EdgeType.IMPORTS.value, 0) > 0:
            available_layers.append("dependencies")
        if node_counts.get(NodeType.API_ROUTE.value, 0) > 0 or node_counts.get(NodeType.DATABASE_MODEL.value, 0) > 0:
            available_layers.append("api_flow")
        if node_counts.get(NodeType.CLASS.value, 0) > 0 or node_counts.get(NodeType.FUNCTION.value, 0) > 0:
            available_layers.append("symbols")
        if len(nodes_out) > 1:
            available_layers.insert(0, "full")

        stats = {
            "total_nodes": len(nodes_out),
            "total_edges": len(edges_out),
            "raw_nodes": raw_node_count,
            "raw_edges": raw_edge_count,
            "truncated": truncated,
            "node_counts": dict(node_counts),
            "edge_counts": dict(edge_counts),
            "available_layers": available_layers,
            "languages_parsed": sorted({ef.language for ef in extracted_files}),
        }

        return {
            "nodes": nodes_out,
            "edges": edges_out,
            "stats": stats,
        }
