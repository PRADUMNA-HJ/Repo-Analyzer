from fastapi.testclient import TestClient

from app.analysis.findings import RuleContext, default_registry
from app.architecture import ArchitectureExtractor, GraphBuilder


def test_python_ast_architecture_extraction_and_circular_imports() -> None:
    extractor = ArchitectureExtractor()
    files = {
        "app/main.py": (
            "from fastapi import APIRouter\n"
            "from app.service import helper_fn\n"
            "router = APIRouter()\n"
            "@router.get('/items')\n"
            "async def list_items():\n"
            "    return helper_fn()\n"
        ),
        "app/service.py": (
            "from app.main import list_items\n"
            "from app.models import Item\n"
            "def helper_fn():\n"
            "    return Item\n"
        ),
        "app/models.py": (
            "class Base:\n"
            "    pass\n"
            "class Item(Base):\n"
            "    id: int\n"
            "    title: str\n"
        ),
        "app/broken.py": "def broken(:\n    pass\n",
    }
    graph = extractor.extract_graph("demo-arch", list(files.keys()), files)
    node_ids = {n["id"] for n in graph["nodes"]}
    node_types = {n["type"] for n in graph["nodes"]}
    edge_keys = {(e["source"], e["type"], e["target"]) for e in graph["edges"]}

    assert "PROJECT" in node_types
    assert "API_ROUTE" in node_types
    assert "DATABASE_MODEL" in node_types
    assert "EXTERNAL_PACKAGE" in node_types
    assert "file:app/main.py" in node_ids
    assert ("file:app/main.py", "IMPORTS", "file:app/service.py") in edge_keys
    assert ("file:app/service.py", "IMPORTS", "file:app/main.py") in edge_keys

    # Circular import rule detects the cycle cleanly
    ctx = RuleContext(
        repository_name="demo-arch",
        tree_paths=list(files.keys()),
        file_contents=files,
        architecture_graph=graph,
    )
    findings = default_registry.run_all(ctx)
    assert any(f.rule_id == "ARCH-001" for f in findings)


def test_multilanguage_architecture_adapters() -> None:
    extractor = ArchitectureExtractor()
    files = {
        "web/App.tsx": "import React from 'react';\nimport { api } from './api';\nexport function App() { return null; }\n",
        "web/api.ts": "export const api = () => {};\n",
        "srv/Controller.java": 'import org.springframework.web.bind.annotation.*;\nclass Controller { @GetMapping("/hi") String hi() { return "hi"; } }\n',
        "cmd/main.go": 'package main\nimport "fmt"\ntype Server struct{}\nfunc main() { fmt.Println("ok") }\n',
        "src/lib.rs": "use std::io;\npub struct Engine {}\npub fn run() {}\n",
        "include/core.hpp": '#include "base.hpp"\nclass Core : public Base {};\n',
    }
    graph = extractor.extract_graph("polyglot", list(files.keys()), files)
    langs = set(graph["stats"]["languages_parsed"])
    assert {"TypeScript", "Java", "Go", "Rust", "C/C++"}.issubset(langs)


def test_graph_builder_enforces_size_limit_and_deduplicates() -> None:
    extractor = ArchitectureExtractor()
    files = {f"pkg/mod_{i}.py": f"def fn_{i}():\n    return {i}\n" for i in range(40)}
    extracted = [ef for p, c in files.items() if (ef := extractor.extract_file(p, c))]
    builder = GraphBuilder(max_nodes=15, max_edges=20)
    graph = builder.build("huge-repo", list(files.keys()), extracted)
    assert graph["stats"]["truncated"] is True
    assert len(graph["nodes"]) <= 15
    assert len(graph["edges"]) <= 20
    # Verify node IDs are unique
    node_ids = [n["id"] for n in graph["nodes"]]
    assert len(node_ids) == len(set(node_ids))


def test_architecture_api_endpoints(client: TestClient) -> None:
    an_res = client.post("/api/v1/analysis", json={"github_url": "https://github.com/octocat", "demo_mode": True})
    assert an_res.status_code == 200
    analysis_id = an_res.json()["analysis_id"]

    arch_res = client.get(f"/api/v1/analyses/{analysis_id}/architecture")
    assert arch_res.status_code == 200
    data = arch_res.json()
    assert len(data["nodes"]) >= 3
    assert len(data["edges"]) >= 2

    # Layer filter
    api_layer = client.get(f"/api/v1/analyses/{analysis_id}/architecture?layer=api_flow")
    assert api_layer.status_code == 200

    # Search
    srch = client.get(f"/api/v1/analyses/{analysis_id}/architecture/search?q=event")
    assert srch.status_code == 200
    assert len(srch.json()) >= 1

    # Node detail
    target_node = data["nodes"][0]["id"]
    det = client.get(f"/api/v1/analyses/{analysis_id}/architecture/nodes/{target_node}")
    assert det.status_code == 200
    assert det.json()["node"]["id"] == target_node

    # 404 for missing analysis
    missing = client.get("/api/v1/analyses/does-not-exist/architecture")
    assert missing.status_code == 404
