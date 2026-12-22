# RepoScope — Evidence-Backed Findings Engine

**Analyzer Version:** `3.1.0`  
**Rubric Version:** `2.1.0`  
**Ruleset Version:** `1.0.0`  

---

## 1. Overview

The Evidence-Backed Findings Engine upgrades RepoScope's deterministic 8-pillar scoring engine so that every meaningful score deduction maps back to a verifiable, persisted technical finding.

Each finding records:
- **Rule ID & Category** (`SEC-001`..`PERF-002`)
- **Primary Scoring Pillar** (one of the 8 existing rubric IDs)
- **Severity** (`CRITICAL`, `HIGH`, `MEDIUM`, `LOW`, `INFO`)
- **Confidence** (`HIGH`, `MEDIUM`, `LOW`) — tracked independently from severity
- **Source Location** (`file_path`, `start_line`, `end_line`, `symbol_name`)
- **Evidence Summary & Redacted Excerpt**
- **Recommendation & Remediation Guidance**
- **Review Status** (`OPEN`, `ACKNOWLEDGED`, `RESOLVED`, `ACCEPTED_RISK`)
- **Stable SHA-256 Fingerprint**

---

## 2. Rule Registry & Built-In Rules (27 Rules)

Location: `backend/app/analysis/findings/`

- `base_rule.py`: `AnalysisRule` abstract base interface (`supports(context)`, `analyze(context)`).
- `registry.py`: `RuleRegistry` orchestrating rule discovery/registration, defense-in-depth secret redaction, fingerprint assignment, and deduplication.
- `redaction.py`: Centralized secret redaction preventing raw credentials, AWS keys, GitHub tokens, private keys, or database passwords from appearing in findings, excerpts, logs, or PDFs.
- `fingerprint.py`: Line-number-independent SHA-256 hashing over `(rule_id, normalized_repo, normalized_path, normalized_symbol, normalized_signature)`.

| Category | Count | Rule IDs |
| :--- | :--- | :--- |
| Security | 6 | `SEC-001` (Hardcoded credentials), `SEC-002` (eval/exec/Function), `SEC-003` (shell=True), `SEC-004` (HTTP URLs), `SEC-005` (dangerouslySetInnerHTML), `SEC-006` (DEBUG/CORS defaults) |
| Maintainability | 6 | `MAINT-001` (Long function >60L), `MAINT-002` (Large class), `MAINT-003` (CC >10), `MAINT-004` (Nesting >=5), `MAINT-005` (File >400 LOC), `MAINT-006` (Duplicate normalized blocks) |
| Testing | 4 | `TEST-001` (Missing test suite), `TEST-002` (Assertion-free test file), `TEST-003` (Untested core module heuristic), `TEST-004` (Missing CI workflow) |
| Documentation | 4 | `DOC-001` (Missing README), `DOC-002` (Missing setup section), `DOC-003` (Missing `.env.example`), `DOC-004` (Low Python docstring coverage) |
| Architecture | 3 | `ARCH-001` (Circular static import cycle), `ARCH-002` (High fan-out >=8), `ARCH-003` (Flat root layout) |
| Reliability | 2 | `REL-001` (Bare/silent exception handler), `REL-002` (I/O without local error handling) |
| Performance (static indicators) | 2 | `PERF-001` (Expensive call inside loop), `PERF-002` (Triple-nested loop) |

---

## 3. Scoring Integration & Mathematical Formula

Location: `backend/app/analysis/findings/scoring_integration.py` & `scoring_engine.py`

1. Findings are deduplicated by `fingerprint` before scoring.
2. Each finding contributes to **one primary pillar**:
   `penalty = severity_penalty × confidence_multiplier`
   - Severity penalties: `CRITICAL=2.0`, `HIGH=1.0`, `MEDIUM=0.4`, `LOW=0.15`, `INFO=0.0`
   - Confidence multipliers: `HIGH=1.0`, `MEDIUM=0.75`, `LOW=0.4`
3. Caps prevent double-counting or score collapse:
   - Per `(pillar, rule_id)` cap: `2.5` pts
   - Per pillar total cap: `5.0` pts
4. Final pillar scores remain clamped within `[1.0, 10.0]` and aggregate using the existing 8-pillar rubric weights (sum = 100%).
5. When a signal is already penalized by the legacy rubric baseline (e.g., critical hardcoded secret, missing tests directory, or missing README), overlapping deductions are capped to avoid double-counting.

---

## 4. API Endpoints

- `GET /api/v1/findings/rules` — Catalog of all registered rules.
- `GET /api/v1/analyses/{analysis_id}/findings` — Filterable (`severity`, `pillar`, `category`, `status`, `file_path`, `repository`, `q`), sortable, paginated findings + rollup summary.
- `GET /api/v1/analyses/{analysis_id}/findings/{finding_id}` — Single finding evidence detail.
- `PATCH /api/v1/analyses/{analysis_id}/findings/{finding_id}/status` — RBAC-protected status transition (`FACULTY`, `ADMIN`, `REVIEWER`) with audit record logging.

---

## 5. Known Static Analysis Limitations

- Static rules detect *potential* issues; a suspicious literal or pattern requires human confirmation before treating it as a confirmed vulnerability.
- Performance rules (`PERF-001`, `PERF-002`) flag static control-flow patterns only and **do not measure runtime latency, memory, or loop cardinality**.
- Multi-language coverage is deepest for **Python** (full `ast` parsing); JavaScript/TypeScript and other languages rely on structured regex heuristics where AST parsing is not bundled.
