# GitHub Pull Request Quality Gate

RepoScope evaluates pull requests using deterministic static analysis policies without executing untrusted code.

## Integration Modes
1. **GitHub Webhook / App** (`POST /api/v1/integrations/github/webhooks`)
   - Verifies `X-Hub-Signature-256` (`sha256=<hex>`) HMAC-SHA256 over raw unparsed request body bytes using `hmac.compare_digest`.
   - Deduplicates deliveries using `X-GitHub-Delivery` stored in `github_webhook_deliveries`.
   - Handles `ping`, `installation`, and `pull_request` (`opened`, `synchronize`, `reopened`, `closed`).
   - Marks older commit runs `is_stale=True` when newer `head_sha` commits arrive.
2. **GitHub Actions Reusable Workflow** (`.github/workflows/reposcope-quality.yml`)
   - Uses minimal permissions (`contents: read`, `pull-requests: read`, `checks: write`).
   - Skips write-secret execution on forked PRs (`github.event.pull_request.head.repo.full_name == github.repository`).
   - Submits HMAC-signed metadata to `POST /api/v1/integrations/github/actions-report`.

## Quality Gate Policy (`quality_gate_policies`)
- Modes: `PASS` (advisory), `WARNING` (neutral), `BLOCKING` (fails on policy violations).
- Thresholds: `min_score`, `max_new_high_findings`, `block_new_critical`, `max_security_regression`, `require_completed_analysis`.
- Analysis errors return `ERROR`, cleanly separated from policy failures (`FAIL`).
- Incompatible base/head rubric versions generate an explicit warning.

## GitHub Checks & Comments
- When `GITHUB_TOKEN` (or App installation token) is configured, `GitHubChecksPublisher` calls the official Checks API (`POST/PATCH /repos/{owner}/{repo}/check-runs`) and maintains one bot-owned comment identified by `<!-- reposcope-pr-summary -->`.
- When credentials are not configured, publishing gracefully skips without fabricating check success.
