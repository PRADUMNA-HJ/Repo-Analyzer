# RepoScope — Analysis Snapshots & Project Comparison

## 1. Snapshot Persistence Model

Every completed analysis stores an immutable revision snapshot in `evaluations` (extended via migration `a1c4e9f20b3d`):
- `branch`, `commit_sha`
- `analyzer_version` (default `3.1.0`)
- `rubric_version` (default `2.1.0`)
- `ruleset_version` (default `1.0.0`)
- `architecture_summary`
- Durable job fields (`job_status`, `job_stage`, `job_progress`, `job_error`, `claimed_by`)

Related immutable payloads live in:
- `analysis_findings`: normalized findings with stable SHA-256 fingerprints
- `architecture_snapshots`: graph nodes, edges, and summary statistics per analyzed repository

---

## 2. Version-Aware Comparison Service

Location: `backend/app/services/comparison_service.py`

Compares two persisted snapshots (`from` and `to`) across:
- **Score Changes**: overall delta + per-pillar deltas (`IMPROVED`, `REGRESSED`, `UNCHANGED`, `UNAVAILABLE`). When `rubric_version` differs between snapshots, raw score deltas are suppressed and compatibility warnings are returned so unrelated rubric scales are never presented as fake progress.
- **Finding Changes (via stable fingerprint)**: `NEW`, `RESOLVED`, `PERSISTENT`, `SEVERITY_CHANGED`, and `UNVERIFIABLE`. If a file experienced a parse error in the latest snapshot, its prior findings are marked `UNVERIFIABLE` rather than falsely marked `RESOLVED`.
- **Architecture Changes**: added/removed files, symbols, and dependency edges.
- **Metadata Changes**: commit SHA, branch, analyzer version, rubric version, and ruleset version.

---

## 3. API Endpoints

- `GET /api/v1/analyses/snapshots?repository=&min_score=&max_score=&limit=`
- `GET /api/v1/analyses/{analysis_id}/snapshot`
- `GET /api/v1/analyses/compare?from={analysis_id}&to={analysis_id}`

Access checks prevent `STUDENT` accounts from inspecting other students' private snapshots (`403 Forbidden`).

---

## 4. Frontend Integration

- Standalone route: `/compare` (`ComparePage.tsx`)
- Embedded tab inside `/analyze` workspace (`Compare`)
- Checkbox selection for any two snapshots inside `/history` (`HistoryPage.tsx`) with one-click **Compare Selected (2)** navigation
