# RepoScope — AI-Powered Repository Mentor

## 1. Provider Abstraction
Location: `backend/app/ai/`
- `base_provider.py`: `LLMProvider` ABC (`generate_response`, `stream_response`, `health_check`).
- `providers/gemini_provider.py`: Google Gemini REST + SSE streaming (`gemini-2.0-flash` default).
- `providers/openai_provider.py`: Optional OpenAI-compatible Chat Completions + SSE streaming (`gpt-4o-mini` default).
- `provider_factory.py`: Runtime selection via `AI_PROVIDER`.

When no backend API key is configured, RepoScope remains fully operational and honestly returns `status: "UNCONFIGURED"` with static repository citations (never fabricates fake AI answers).

## 2. Environment Variables (Backend-Only)
- `AI_PROVIDER=gemini` (`gemini` or `openai`)
- `AI_MODEL=` (optional model override)
- `GEMINI_API_KEY=`
- `OPENAI_API_KEY=`
- `AI_REQUEST_TIMEOUT=30`
- `AI_MAX_CONTEXT_TOKENS=6000`
- `AI_RATE_LIMIT_PER_MINUTE=20`

## 3. Retrieval & API Endpoints
- `GET /api/v1/mentor/status`
- `POST /api/v1/mentor/conversations`
- `GET /api/v1/mentor/conversations`
- `GET /api/v1/mentor/conversations/{conversation_id}`
- `PATCH /api/v1/mentor/conversations/{conversation_id}`
- `DELETE /api/v1/mentor/conversations/{conversation_id}`
- `POST /api/v1/mentor/conversations/{conversation_id}/messages`
- `POST /api/v1/mentor/conversations/{conversation_id}/messages/stream` (SSE)

Context retrieval is strictly scoped to one `analysis_id` / commit SHA, pulls relevant findings, architecture routes/models/symbols, improvement tasks, and dependency summary, and returns clickable safe GitHub citations.
