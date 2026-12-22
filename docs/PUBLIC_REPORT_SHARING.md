# Public Shareable Reports & QR Showcase

RepoScope allows generating tokenized read-only evaluation reports viewable at `/shared/{token}` without authentication.

## Token Security
- Raw tokens are generated with `secrets.token_urlsafe(32)` (256 bits of entropy).
- Only `SHA-256(token)` is persisted in `shareable_reports.token_hash` alongside a short `token_prefix`.
- Raw share URLs are returned **once** upon creation or regeneration.
- Tokens support expiration (`expires_at`), manual revocation (`410 Gone`), and rotation (`POST /api/v1/reports/{id}/regenerate`).
- Public reads are rate-limited via `SlidingWindowRateLimiter` (`PUBLIC_REPORT_RATE_LIMIT_PER_MINUTE`).

## Visibility & Redaction
- Configurable per-report section toggles (`overview`, `scores`, `projects`, `tech_stack`, `recommendations`, `findings`, `architecture`, `reviewer_comments`).
- `findings`, `architecture`, and `reviewer_comments` default to **hidden (`false`)**.
- Confidential reviewer comments require explicit opt-in (`include_reviewer_comments=true` AND `visible_sections.reviewer_comments=true`).
- All exported text fields pass through `redact_secrets`.

## Local QR Code Generation
- QR codes are generated entirely client-side using `qrcode.react` (`<QRCodeSVG>`).
- Share tokens are never sent to external QR rendering APIs.
