# RepoScope — AI Security & Privacy Controls

1. **Untrusted Data Isolation:** All retrieved repository text (findings, READMEs, architecture nodes, symbols) is wrapped in `<untrusted_repository_evidence>...</untrusted_repository_evidence>` with explicit system instructions forbidding following embedded commands.
2. **Secret Redaction:** `redact_secrets()` runs on retrieved evidence, stored user questions, and returned assistant responses before storage or display.
3. **Backend-Only Secrets:** `GEMINI_API_KEY` and `OPENAI_API_KEY` are never exposed to frontend bundles, logs, or API responses.
4. **Read-Only Mentor:** The AI Mentor cannot execute shell commands, edit files, or create pull requests.
5. **Owner Isolation & RBAC:** Student conversations cannot be read by other student accounts (`403 Forbidden`).
6. **Rate Limiting:** Per-user sliding-window limits apply to AI requests, dependency scans, and plan generation (`AI_RATE_LIMIT_PER_MINUTE`, `SCAN_RATE_LIMIT_PER_MINUTE`).
7. **Honest External Processing Notice:** The UI clearly shows when an external AI provider is configured or unconfigured.
