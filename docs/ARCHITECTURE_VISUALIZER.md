# RepoScope — Interactive Software Architecture Visualizer

## 1. Overview

The Architecture Visualizer extracts static structure, symbols, API routes, database models, and module dependency relationships from inspected repository source files and renders them interactively using **React Flow (`@xyflow/react`)**.

---

## 2. Backend Extraction Pipeline

Location: `backend/app/architecture/`

- `graph_models.py`: `NodeType`, `EdgeType`, `RelationshipOrigin`, `ArchNode`, `ArchEdge`, and extracted symbol dataclasses.
- `adapters/python_adapter.py`: Full Python `ast` adapter extracting imports (absolute & relative), classes, inheritance bases, methods, functions, parameters, internal call hints, FastAPI/Flask routes, and SQLAlchemy-style models.
- `adapters/javascript_adapter.py`: Structured regex adapter for JS/JSX/TS/TSX (ES imports, `require()`, classes, functions, Express routes).
- `adapters/generic_adapters.py`: Structured heuristic adapters for Java (including Spring mappings), Go, Rust, and C/C++.
- `graph_builder.py`: Builds stable-ID, deduplicated graphs (`project:...`, `dir:...`, `file:...`, `class:...`, `model:...`, `fn:...`, `route:...`, `ext:...`) and enforces configurable size bounds (`MAX_GRAPH_NODES=250`, `MAX_GRAPH_EDGES=600`). Higher-priority architectural nodes (`PROJECT`, `API_ROUTE`, `DATABASE_MODEL`, `CLASS`, `FILE`) are retained first when trimming large graphs.
- `extractor.py`: High-level orchestrator invoking matching adapters and returning `{nodes, edges, stats}`.

Every edge includes `confidence` (`HIGH`, `MEDIUM`, `LOW`) and `relationship_origin` (`TREE_STRUCTURE`, `STATIC_AST`, `STATIC_IMPORT`, `FRAMEWORK_PATTERN`, `REGEX_HEURISTIC`, `INFERRED`).

---

## 3. API Endpoints

- `GET /api/v1/analyses/{analysis_id}/architecture?repository=&layer=&node_types=&limit=`
- `GET /api/v1/analyses/{analysis_id}/architecture/nodes/{node_id}?repository=`
- `GET /api/v1/analyses/{analysis_id}/architecture/search?q=&repository=&limit=`

All endpoints verify analysis existence, enforce ownership/role access (`STUDENT` isolation), and generate safe GitHub blob source URLs strictly constrained to `https://github.com/`.

---

## 4. Frontend Capabilities

Component: `frontend/src/components/analyzer/ArchitectureExplorer.tsx`

- Zoom, pan, fit view, controls, minimap, and reset layout.
- Layer modes: **Full Graph**, **Directory & Files**, **Module Dependencies**, **API & Backend Flow**, **Classes & Functions** (only layers actually extracted are offered).
- Real-time node search & node-type visibility toggles.
- Connected-node highlighting on click, with dashed amber lines denoting inferred/low-confidence edges.
- Node Inspector side panel showing metadata, methods/fields, imports, dependents, associated findings, and safe GitHub source links.

---

## 5. Known Limitations

- Dynamic imports, runtime dependency injection, reflection, and monkey-patching cannot be resolved statically.
- Cross-language parsing outside Python uses structured regex heuristics (`parser_mode: REGEX_HEURISTIC`) rather than full compiler ASTs.
- Route-to-model links (`MAPS_TO_MODEL`) are inferred statically from matching handler calls and explicitly labeled `INFERRED` / `LOW` confidence.
