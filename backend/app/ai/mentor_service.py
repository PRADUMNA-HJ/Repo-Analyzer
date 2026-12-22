"""AI Repository Mentor orchestration service."""
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.base_provider import ProviderNotConfiguredError, ProviderRequestError
from app.ai.context_builder import SYSTEM_MENTOR_PROMPT, build_repository_context
from app.ai.provider_factory import get_llm_provider
from app.analysis.findings.redaction import redact_secrets
from app.models.part2 import MentorConversation, MentorMessage


class MentorService:
    """Repository-aware read-only AI mentor with strict scoping and citation grounding."""

    @staticmethod
    async def ask(
        db: AsyncSession,
        conversation: MentorConversation,
        question: str,
    ) -> MentorMessage:
        # Persist sanitized user question
        clean_q = (redact_secrets(question.strip()) or "").strip()
        db.add(MentorMessage(
            conversation_id=conversation.id,
            role="user",
            content=clean_q,
            citations_json=[],
            status="COMPLETE",
        ))
        await db.flush()

        # Build isolated repository context strictly bound to conversation.analysis_id
        context_block, citations, _ = await build_repository_context(db, conversation.analysis_id, clean_q)
        provider = get_llm_provider(conversation.ai_provider)

        if not provider.is_configured():
            msg = MentorMessage(
                conversation_id=conversation.id,
                role="assistant",
                content=(
                    f"AI Repository Mentor is currently **not configured** on the backend "
                    f"(no API key set for provider `{provider.provider_name}`). "
                    f"Core static analysis, findings, architecture visualization, improvement planning, "
                    f"and dependency scanning remain fully operational. "
                    f"Set `GEMINI_API_KEY` (or `OPENAI_API_KEY` with `AI_PROVIDER=openai`) in backend environment variables to enable AI answers."
                ),
                citations_json=citations[:6],
                provider_used=provider.provider_name,
                status="UNCONFIGURED",
            )
            db.add(msg)
            await db.commit()
            await db.refresh(msg)
            return msg

        # Load recent conversation history for follow-ups (strictly scoped to this conversation)
        hist_res = await db.execute(
            select(MentorMessage)
            .where(MentorMessage.conversation_id == conversation.id)
            .order_by(MentorMessage.created_at)
        )
        history = list(hist_res.scalars().all())[-8:]
        llm_messages: List[Dict[str, str]] = [
            {"role": "user", "content": context_block},
        ]
        for h in history:
            if h.role in ("user", "assistant") and h.status != "ERROR":
                llm_messages.append({"role": h.role, "content": h.content})

        try:
            result = await provider.generate_response(SYSTEM_MENTOR_PROMPT, llm_messages)
            safe_answer = redact_secrets(result.text) or ""
            assistant_msg = MentorMessage(
                conversation_id=conversation.id,
                role="assistant",
                content=safe_answer,
                citations_json=citations,
                provider_used=f"{result.provider}:{result.model}",
                status="COMPLETE",
            )
        except (ProviderNotConfiguredError, ProviderRequestError) as exc:
            assistant_msg = MentorMessage(
                conversation_id=conversation.id,
                role="assistant",
                content=f"AI Mentor error: {exc}",
                citations_json=[],
                provider_used=provider.provider_name,
                status="ERROR",
            )

        db.add(assistant_msg)
        await db.commit()
        await db.refresh(assistant_msg)
        return assistant_msg

    @staticmethod
    async def stream_answer(
        db: AsyncSession,
        conversation: MentorConversation,
        question: str,
    ) -> Tuple[List[Dict[str, Any]], AsyncIterator[str], str]:
        """Prepare repository context and return (citations, text_chunk_stream, provider_name)."""
        clean_q = (redact_secrets(question.strip()) or "").strip()
        db.add(MentorMessage(
            conversation_id=conversation.id,
            role="user",
            content=clean_q,
            citations_json=[],
            status="COMPLETE",
        ))
        await db.commit()

        context_block, citations, _ = await build_repository_context(db, conversation.analysis_id, clean_q)
        provider = get_llm_provider(conversation.ai_provider)

        async def _unconfigured_gen() -> AsyncIterator[str]:
            yield (
                f"AI Repository Mentor is not configured on the backend (no API key set for `{provider.provider_name}`). "
                "Configure `GEMINI_API_KEY` or `OPENAI_API_KEY` to enable live AI responses."
            )

        if not provider.is_configured():
            return citations[:6], _unconfigured_gen(), "UNCONFIGURED"

        llm_messages = [
            {"role": "user", "content": context_block},
            {"role": "user", "content": clean_q},
        ]
        return citations, provider.stream_response(SYSTEM_MENTOR_PROMPT, llm_messages), provider.provider_name
