# Hackathon Evaluation Workspace

RepoScope Part 3 extends the academic evaluation foundation into a full hackathon management and judging workspace.

## Core Entities (`backend/app/models/part3.py`)
- `hackathons`: Event metadata, lifecycle status, timezone-aware dates, `max_team_size`, `allow_multi_team`, `blind_judging`, versioned `rubric_json`, optional `composite_config_json`.
- `hackathon_teams` / `team_members`: Team registration enforcing duplicate-membership prevention, team size limits, and deadline locks.
- `project_submissions` / `submission_versions`: Immutable versioned snapshots capturing repository URL, branch, commit SHA, demo links, and linked RepoScope `analysis_id`.
- `reviewer_assignments` / `reviewer_evaluations`: Multiple judge assignments with self-review prevention, conflict-of-interest flagging, draft/finalized workflow, and reviewer isolation.
- `evaluation_audit_logs` / `published_results`: Immutable audit records and versioned leaderboard publications.

## Scoring Integrity
- **Automated RepoScope technical score** and **human judge score** are always returned and displayed separately.
- Optional composite weighting only runs when explicitly enabled by the organizer via `composite_config_json`.
- Incomplete review sets are explicitly labeled `PROVISIONAL`.
- Competition ranking handles ties transparently (`1, 1, 3...`).
- Rubric weights must sum to `100.0%`; modifying criteria after evaluations exist requires incrementing `rubric_version`.

## Key API Endpoints (`/api/v1/hackathons`)
- `GET /default-rubric`, `POST ""`, `GET ""`, `GET /{id}`, `PATCH /{id}`, `POST /{id}/status`
- `POST /{id}/teams`, `GET /{id}/teams`, `POST /{id}/teams/{team_id}/members`, `DELETE /{id}/teams/{team_id}/members/{user_id}`
- `POST /{id}/submissions`, `GET /{id}/submissions`, `GET /{id}/submissions/{sub_id}`, `PUT /{id}/submissions/{sub_id}`, `GET /{id}/submissions/{sub_id}/pdf`
- `POST /{id}/assignments`, `DELETE /{id}/assignments/{assignment_id}`, `GET /{id}/my-assignments`
- `POST /{id}/submissions/{sub_id}/evaluations`, `GET /{id}/submissions/{sub_id}/evaluations`
- `GET /{id}/leaderboard`, `GET /{id}/analytics`, `POST /{id}/publish-results`, `GET /{id}/audit`
