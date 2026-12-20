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
    language: Literal["en", "hi", "pa"] = "en"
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


def _enrich_context_from_db(
    context: Dict[str, Any],
    payload: AgentRecommendRequest,
) -> Dict[str, Any]:
    """Attach real listing/requirement facts from PostgreSQL when IDs are supplied."""
    if payload.residue_id is None and payload.requirement_id is None:
        return context
    try:
        from backend.database import SessionLocal
        from backend.models import BuyerRequirement, ResidueListing

        with SessionLocal() as db:
            if payload.residue_id is not None:
                listing = db.get(ResidueListing, payload.residue_id)
                if listing is not None:
                    context.setdefault("listing", {
                        "crop_type": listing.crop_type,
                        "state": listing.state,
                        "district": listing.district,
                        "available_quantity_t": float(listing.available_quantity_t),
                        "asking_price_per_tonne_inr": float(listing.asking_price_per_tonne_inr),
                        "harvest_date": str(listing.harvest_date),
                        "field_clearing_deadline": str(listing.field_clearing_deadline),
                        "storage_conditions": listing.storage_conditions,
                    })
            if payload.requirement_id is not None:
                req = db.get(BuyerRequirement, payload.requirement_id)
                if req is not None:
                    context.setdefault("requirement", {
                        "crop_type": req.crop_type,
                        "quantity_t": float(req.quantity),
                        "offered_price_per_tonne_inr": float(req.price),
                        "deadline": str(req.deadline),
                        "quality_requirements": req.quality_requirements,
                    })
    except Exception:
        logger.debug("Skipping DB context enrichment for /agent/recommend.", exc_info=True)
    return context


def _apply_language_instruction(
    question: Optional[str],
    language: str,
) -> Optional[str]:
    if language == "hi":
        lang_rule = (
            "IMPORTANT: Write your entire response ONLY in simple, easy-to-understand Hindi "
            "(Devanagari script). Do not use English sentences or headings."
        )
    elif language == "pa":
        lang_rule = (
            "IMPORTANT: Write your entire response ONLY in simple, easy-to-understand Punjabi "
            "(Gurmukhi script). Do not use English sentences or headings."
        )
    else:
        return question
    base = (question or "Give practical advice for this user.").strip()
    return f"{base}\n\n{lang_rule}"


@router.post("/agent/recommend", response_model=AgentRecommendResponse)
async def recommend_action(payload: AgentRecommendRequest) -> dict[str, Any]:
    """Generate an advisory recommendation without executing any marketplace transaction."""
    context = _build_context(payload)
    context = await run_in_threadpool(_enrich_context_from_db, context, payload)
    prompt_question = _apply_language_instruction(payload.question, payload.language)
    # Run advisory generation without autonomous tool retry loops when called from UI buttons.
    try:
        return await run_in_threadpool(
            generate_recommendation,
            role=payload.role,
            question=prompt_question,
            context=context or None,
            tools=[],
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
