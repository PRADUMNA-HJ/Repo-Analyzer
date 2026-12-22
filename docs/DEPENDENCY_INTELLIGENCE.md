# RepoScope — Dependency & Security Intelligence (SCA)

## 1. Supported Ecosystems & Files
Location: `backend/app/dependencies_analyzer/`
- **JavaScript / TypeScript (npm):** `package.json`, `package-lock.json`, `pnpm-lock.yaml`, `yarn.lock`
- **Python (PyPI):** `requirements.txt`, `pyproject.toml`, `poetry.lock`, `Pipfile.lock`
- **Java (Maven / Gradle):** `pom.xml`, `build.gradle`, `build.gradle.kts`
- **Go:** `go.mod`, `go.sum`
- **Rust (crates.io):** `Cargo.toml`, `Cargo.lock`
- **C++:** `conanfile.txt`, `vcpkg.json`

Manifest ranges (e.g., `^18.3.1`, `>=2.28.0`) are kept distinct from resolved versions — only exact pins or lockfile entries populate `resolved_version`.

## 2. Vulnerability Intelligence (OSV.dev)
- Verified official API:
  - `POST https://api.osv.dev/v1/querybatch` (batched up to 100 queries)
  - `GET https://api.osv.dev/v1/vulns/{id}` (full advisory detail)
- Advisories are cached persistently in `vulnerability_advisories` with TTL `ADVISORY_CACHE_TTL_HOURS` (default `24h`).
- Scan status honestly distinguishes `COMPLETED`, `INCOMPLETE`, `UNAVAILABLE`, and `NO_MANIFESTS`. A failed OSV lookup is **never** displayed as zero vulnerabilities.
- Static version matching does **not** prove runtime reachability of a vulnerable code path.

## 3. License Compliance
`license_service.py` classifies extracted SPDX metadata into `PERMISSIVE`, `REVIEW_REQUIRED`, or `UNKNOWN`. All classifications are informational engineering metadata, **not legal advice**.

## 4. API Endpoints
- `POST /api/v1/analyses/{analysis_id}/dependencies/scan`
- `GET /api/v1/analyses/{analysis_id}/dependencies`
- `GET /api/v1/analyses/{analysis_id}/dependencies/graph`
- `GET /api/v1/analyses/{analysis_id}/dependencies/vulnerabilities`
- `GET /api/v1/analyses/{analysis_id}/dependencies/licenses`
- `GET /api/v1/analyses/{analysis_id}/dependencies/{dependency_id}`
