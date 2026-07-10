from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.security import get_current_user, require_roles
from app.db.models import User as UserModel
from app.db.session import get_session
from app.services.ai_query_service import AiQueryService
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/ai", tags=["ai"])


class AIQueryRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)


class AIQueryResponse(BaseModel):
    answer: str
    context_used: list[str]
    tokens_used: int
    latency_ms: int
    query_id: str


class AIRatingRequest(BaseModel):
    rating: int = Field(ge=1, le=5)


@router.post("/query", response_model=AIQueryResponse)
async def ai_query(
    body: AIQueryRequest,
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    service = AiQueryService(session)
    try:
        result = await service.answer(body.question, user.tenant_id, user.user_id)
    except RuntimeError as e:
        message = str(e)
        status_code = (
            status.HTTP_503_SERVICE_UNAVAILABLE
            if "not configured" in message.lower() or "unsupported" in message.lower()
            else status.HTTP_502_BAD_GATEWAY
        )
        raise HTTPException(status_code=status_code, detail=message) from e
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"AI query failed: {e}") from e
    return result


@router.patch("/query/{query_id}/rating")
async def rate_ai_query(
    query_id: str,
    body: AIRatingRequest,
    user: UserModel = Depends(require_roles("admin", "supervisor", "analyst")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    service = AiQueryService(session)
    try:
        await service.rate_query(uuid.UUID(query_id), user.tenant_id, user.user_id, body.rating)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    return {"status": "ok"}
