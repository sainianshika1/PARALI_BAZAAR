"""FastAPI route for the advisory-only Strands AI agent coordinator."""

from __future__ import annotations

import logging
from typing import Any, Dict, Literal, Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from backend.agents.coordinator import (
    AgentCoordinatorError,
    AgentDependencyError,
    AgentExecutionError,
    generate_recommendation,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["agent"])


class AgentRecommendRequest(BaseModel):
    """Request body compatible with HelpChat.jsx and Dashboard.jsx calls."""

    model_config = ConfigDict(extra="ignore")

    role: Literal["farmer", "owner"]
    question: Optional[str] = Field(default=None, max_length=2000)
    farmer_id: Optional[UUID] = None
    owner_id: Optional[UUID] = None
    residue_id: Optional[UUID] = None
    requirement_id: Optional[UUID] = None
    context: Optional[Dict[str, Any]] = None


class AgentRecommendResponse(BaseModel):
    """Advisory-only AI recommendation response."""

    status: Literal["success"]
    role: Literal["farmer", "owner"]
    recommendation: str
    advisory_only: bool = True
    requires_user_approval: bool = True
    model_id: str


def _build_context(payload: AgentRecommendRequest) -> Dict[str, Any]:
    merged: Dict[str, Any] = dict(payload.context or {})
    if payload.farmer_id is not None:
        merged.setdefault("farmer_id", str(payload.farmer_id))
    if payload.owner_id is not None:
        merged.setdefault("owner_id", str(payload.owner_id))
    if payload.residue_id is not None:
        merged.setdefault("residue_id", str(payload.residue_id))
    if payload.requirement_id is not None:
        merged.setdefault("requirement_id", str(payload.requirement_id))
    return merged


@router.post("/agent/recommend", response_model=AgentRecommendResponse)
async def recommend_action(payload: AgentRecommendRequest) -> dict[str, Any]:
    """Generate an advisory recommendation without executing any marketplace transaction."""
    context = _build_context(payload)
    try:
        return await run_in_threadpool(
            generate_recommendation,
            role=payload.role,
            question=payload.question,
            context=context or None,
        )
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error
    except AgentDependencyError as error:
        logger.exception("Strands agent dependencies are unavailable.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI recommendation dependencies are temporarily unavailable.",
        ) from error
    except (AgentExecutionError, AgentCoordinatorError) as error:
        logger.exception("Amazon Bedrock agent execution failed.")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="AI recommendation service could not complete the request.",
        ) from error
