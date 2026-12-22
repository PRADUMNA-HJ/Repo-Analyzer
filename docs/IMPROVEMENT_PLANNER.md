# RepoScope — Intelligent Improvement Planner

## 1. Overview
Transforms deterministic Part 1 analysis findings into grouped, prioritized, trackable, and **verifiable** engineering tasks — works completely offline with no AI key required.

## 2. Prioritization Formula
Location: `backend/app/improvement_planner/prioritization.py`

```
raw_score = (severity_base * confidence_weight)
            + domain_impact_bonus
            + file_spread_bonus
            + critical_module_bonus
            + actionability_bonus
```

Clamped to `[0.0, 100.0]`:
- `>= 75.0`: `CRITICAL`
- `>= 50.0`: `HIGH`
- `>= 28.0`: `MEDIUM`
- `<  28.0`: `LOW`

Every task stores its full `priority_reasoning` string for UI transparency.

## 3. Grouping & Task Lifecycle
- Related findings (e.g., multiple `SEC-001` hardcoded credentials) are grouped under one actionable task while preserving every individual `TaskFinding` reference and SHA-256 fingerprint.
- Statuses: `TODO`, `IN_PROGRESS`, `BLOCKED`, `COMPLETED`, `VERIFIED`, `REOPENED`, `WONT_FIX`.
- Marking a task `COMPLETED` is **distinct** from technical verification.
- `POST /api/v1/improvement-tasks/{task_id}/verify` compares linked fingerprints against a **newer** analysis snapshot:
  - `VERIFIED` — all linked fingerprints cleanly absent.
  - `STILL_OPEN` — one or more linked fingerprints still present (reopens `COMPLETED` tasks).
  - `MANUAL_REVIEW_REQUIRED` — custom task without fingerprints, or affected file failed to parse in the latest snapshot (never falsely verified).

## 4. API Endpoints
- `POST /api/v1/improvement-plans`
- `GET /api/v1/improvement-plans`
- `GET /api/v1/improvement-plans/{plan_id}`
- `GET /api/v1/improvement-plans/{plan_id}/progress`
- `POST /api/v1/improvement-plans/{plan_id}/tasks`
- `PATCH /api/v1/improvement-tasks/{task_id}`
- `POST /api/v1/improvement-tasks/{task_id}/verify`
