"""AI-Powered Repository Mentor API endpoints (standard + SSE streaming)."""
import json
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.ai.mentor_service import MentorService
from app.ai.provider_factory import get_llm_provider
from app.auth.access import verify_evaluation_access
from app.auth.dependencies import get_optional_current_user
from app.core.config import settings
from app.db.session import get_db
from app.models.evaluation import Evaluation
from app.models.part2 import MentorConversation, MentorMessage
from app.models.user import User
from app.utils.rate_limiter import SlidingWindowRateLimiter, get_client_rate_key

router = APIRouter(prefix="/mentor", tags=["AI Repository Mentor"])
_ai_limiter = SlidingWindowRateLimiter(max_requests=settings.AI_RATE_LIMIT_PER_MINUTE, window_seconds=60)


class CreateConversationRequest(BaseModel):
    analysis_id: str
    title: Optional[str] = Field(None, max_length=255)


class RenameConversationRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)


class SendMessageRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=4000)


def _check_conv_access(conv: MentorConversation, current_user: Optional[User]) -> None:
    if conv.owner_user_id is None:
        return
    if current_user and (current_user.id == conv.owner_user_id or current_user.role in ("ADMIN", "FACULTY")):
        return
    raise HTTPException(status_code=403, detail="Access denied. You do not own this conversation.")


def _serialize_message(m: MentorMessage) -> Dict[str, Any]:
    return {
        "id": m.id,
        "conversation_id": m.conversation_id,
        "role": m.role,
        "content": m.content,
        "citations": m.citations_json or [],
        "provider_used": m.provider_used,
        "status": m.status,
        "created_at": m.created_at.isoformat(),
    }


def _serialize_conversation(c: MentorConversation, include_messages: bool = False) -> Dict[str, Any]:
    data: Dict[str, Any] = {
        "id": c.id,
        "analysis_id": c.analysis_id,
        "repository_name": c.repository_name,
        "commit_sha": c.commit_sha,
        "title": c.title,
        "ai_provider": c.ai_provider,
        "created_at": c.created_at.isoformat(),
        "updated_at": c.updated_at.isoformat(),
    }
    if include_messages:
        data["messages"] = [_serialize_message(m) for m in (c.messages or [])]
    return data


@router.get("/status")
async def get_mentor_status() -> Dict[str, Any]:
    """Report backend AI provider availability honestly without exposing secrets."""
    provider = get_llm_provider()
    hc = await provider.health_check()
    return {
        **hc,
        "privacy_note": "When enabled, retrieved redacted excerpts and metadata from the active snapshot are sent to the configured AI provider.",
        "read_only": True,
    }


@router.post("/conversations", status_code=status.HTTP_201_CREATED)
async def create_conversation(
    payload: CreateConversationRequest,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> Dict[str, Any]:
    ev_res = await db.execute(
        select(Evaluation).where(Evaluation.id == payload.analysis_id).options(selectinload(Evaluation.projects))
    )
    ev = ev_res.scalar_one_or_none()
    if not ev:
        raise HTTPException(status_code=404, detail=f"Analysis '{payload.analysis_id}' not found.")
    await verify_evaluation_access(db, ev, current_user)

    repo_name = ev.projects[0].name if ev.projects else ev.target_identifier
    conv = MentorConversation(
        analysis_id=ev.id,
        repository_name=repo_name,
        commit_sha=ev.commit_sha,
        title=(payload.title or f"Mentor Chat — {repo_name}").strip(),
        owner_user_id=current_user.id if current_user else None,
        ai_provider=settings.AI_PROVIDER,
    )
    db.add(conv)
    await db.commit()
    await db.refresh(conv)
    return _serialize_conversation(conv, include_messages=False)


@router.get("/conversations")
async def list_conversations(
    analysis_id: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> List[Dict[str, Any]]:
    stmt = select(MentorConversation)
    if analysis_id:
        stmt = stmt.where(MentorConversation.analysis_id == analysis_id)
    if not current_user:
        stmt = stmt.where(MentorConversation.owner_user_id.is_(None))
    elif current_user.role not in ("ADMIN", "FACULTY"):
        stmt = stmt.where(
            (MentorConversation.owner_user_id == current_user.id) | (MentorConversation.owner_user_id.is_(None))
        )
    stmt = stmt.order_by(desc(MentorConversation.updated_at)).limit(50)
    convs = list((await db.execute(stmt)).scalars().all())
    return [_serialize_conversation(c) for c in convs]


@router.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> Dict[str, Any]:
    res = await db.execute(
        select(MentorConversation)
        .where(MentorConversation.id == conversation_id)
        .options(selectinload(MentorConversation.messages))
    )
    conv = res.scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    _check_conv_access(conv, current_user)
    return _serialize_conversation(conv, include_messages=True)


@router.patch("/conversations/{conversation_id}")
async def rename_conversation(
    conversation_id: str,
    payload: RenameConversationRequest,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> Dict[str, Any]:
    conv = await db.get(MentorConversation, conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    _check_conv_access(conv, current_user)
    conv.title = payload.title.strip()
    await db.commit()
    await db.refresh(conv)
    return _serialize_conversation(conv)


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> None:
    conv = await db.get(MentorConversation, conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    _check_conv_access(conv, current_user)
    await db.delete(conv)
    await db.commit()


@router.post("/conversations/{conversation_id}/messages")
async def send_mentor_message(
    conversation_id: str,
    payload: SendMessageRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> Dict[str, Any]:
    key = get_client_rate_key(request.client.host if request.client else None, current_user.id if current_user else None)
    _ai_limiter.check(key, "AI repository mentor")

    conv = await db.get(MentorConversation, conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    _check_conv_access(conv, current_user)

    msg = await MentorService.ask(db, conv, payload.content)
    return _serialize_message(msg)


@router.post("/conversations/{conversation_id}/messages/stream")
async def stream_mentor_message(
    conversation_id: str,
    payload: SendMessageRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    key = get_client_rate_key(request.client.host if request.client else None, current_user.id if current_user else None)
    _ai_limiter.check(key, "AI repository mentor stream")

    conv = await db.get(MentorConversation, conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    _check_conv_access(conv, current_user)

    citations, chunk_gen, provider_label = await MentorService.stream_answer(db, conv, payload.content)

    async def event_stream():
        full_chunks: List[str] = []
        status_label = "UNCONFIGURED" if provider_label == "UNCONFIGURED" else "COMPLETE"
        try:
            yield f"data: {json.dumps({'type': 'meta', 'citations': citations, 'provider': provider_label})}\n\n"
            async for chunk in chunk_gen:
                full_chunks.append(chunk)
                yield f"data: {json.dumps({'type': 'delta', 'text': chunk})}\n\n"
        except Exception as exc:
            status_label = "ERROR"
            yield f"data: {json.dumps({'type': 'error', 'message': str(exc)})}\n\n"
        finally:
            final_text = "".join(full_chunks) or "Stream interrupted."
            db.add(MentorMessage(
                conversation_id=conv.id,
                role="assistant",
                content=final_text,
                citations_json=citations,
                provider_used=provider_label,
                status=status_label,
            ))
            await db.commit()
            yield f"data: {json.dumps({'type': 'done', 'status': status_label})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")
