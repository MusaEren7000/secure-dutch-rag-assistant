"""Endpoint voor gebruikersfeedback op antwoorden."""

from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthenticatedContext, get_rls_db, require_csrf
from app.db.models import AnswerFeedback

router = APIRouter(prefix="/api/feedback", tags=["feedback"])

FeedbackRating = Literal["helpful", "incorrect"]
FeedbackReason = Literal["verouderd", "verkeerde_bron", "onvolledig", "anders"]


class FeedbackRequest(BaseModel):
    """Beoordeling van een gegenereerd antwoord door de gebruiker."""

    rating: FeedbackRating
    reason: FeedbackReason | None = None
    question_preview: str = Field(min_length=1, max_length=200)
    cited_titles: list[str] = Field(default_factory=list, max_length=10)


class FeedbackResponse(BaseModel):
    """Bevestiging van opgeslagen feedback."""

    id: uuid.UUID
    rating: FeedbackRating
    reason: FeedbackReason | None


@router.post("", response_model=FeedbackResponse, status_code=status.HTTP_201_CREATED)
def submit_feedback(
    payload: FeedbackRequest,
    ctx: AuthenticatedContext = Depends(require_csrf),
    db: Session = Depends(get_rls_db),
) -> FeedbackResponse:
    """Sla gebruikersfeedback op voor de continue kwaliteitsverbetering."""
    clean_reason = payload.reason if payload.rating == "incorrect" else None
    clean_titles = list(dict.fromkeys(t.strip()[:200] for t in payload.cited_titles if t.strip()))
    record = AnswerFeedback(
        user_id=ctx.user.id,
        username=ctx.user.username,
        role=ctx.user.role,
        rating=payload.rating,
        reason=clean_reason,
        question_preview=payload.question_preview.strip()[:200],
        cited_titles=clean_titles[:10],
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return FeedbackResponse(
        id=record.id,
        rating=payload.rating,
        reason=clean_reason,
    )
