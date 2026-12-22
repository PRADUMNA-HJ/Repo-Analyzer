# Security & Permissions Matrix (Part 3)

| Capability | Unauthenticated | STUDENT | REVIEWER | FACULTY | ADMIN |
| --- | :---: | :---: | :---: | :---: | :---: |
| View public `/shared/{token}` report | Yes | Yes | Yes | Yes | Yes |
| Create/revoke/regenerate own share report | Demo/Public only | Own | Own | All | All |
| Create/configure hackathons & status | No | No | No | Yes (organizer) | Yes |
| Assign reviewers / publish results / audit logs | No | No | No | Yes (organizer) | Yes |
| Create team & submit project (within deadline) | No | Yes | Yes | Yes | Yes |
| Submit judge evaluation (non-self, no conflict) | No | No | Yes | Yes | Yes |
| View other reviewers' evaluations | No | No | No | Yes (organizer) | Yes |
| View blind-masked team identity before publish | Masked | Masked | Masked | Organizer only | Yes |
| View PR Quality Gate records & policies | Yes | Yes | Yes | Yes | Yes |
| Edit Quality Gate Policy | No | No | No | Yes | Yes |
| Send GitHub webhook events | HMAC-SHA256 required | — | — | — | — |

## Key Safeguards
- **Zero remote code execution:** Static AST and structural heuristics only.
- **Webhook integrity:** Raw-body `X-Hub-Signature-256` verification + `X-GitHub-Delivery` deduplication.
- **Forked PR isolation:** `.github/workflows/reposcope-quality.yml` blocks write-secret execution on forked repositories.
- **Token hygiene:** Raw share tokens, GitHub App keys, and secrets are never stored in plaintext DB columns or logs.
- **Self-review prevention:** Team members cannot be assigned as judges or evaluate their own submission.
