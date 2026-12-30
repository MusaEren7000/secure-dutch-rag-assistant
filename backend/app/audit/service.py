"""Opslag en aggregatie van veilige auditlogs en gebruikersfeedback."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import AnswerFeedback, AuditLog


@dataclass(frozen=True)
class AuditSummaryData:
    """Samenvatting van compliance-audit en feedback voor het partneroverzicht."""

    total_queries: int
    answered_count: int
    refused_count: int
    injection_alerts_total: int
    avg_latency_ms: float
    total_billed_cost_usd: Decimal
    projected_cost_per_1000_usd: Decimal
    feedback_total: int
    feedback_helpful: int
    feedback_incorrect: int
    feedback_by_reason: dict[str, int]
    recent_logs: list[AuditLog]
    recent_feedback: list[AnswerFeedback]


def record_audit_event(
    db: Session,
    *,
    user_id: uuid.UUID | None,
    username: str,
    role: str,
    action: str,
    status: str,
    search_mode: str | None = None,
    cited_titles: Sequence[str] = (),
    injection_alerts_count: int = 0,
    latency_ms: float = 0.0,
    estimated_cost_usd: Decimal = Decimal("0"),
    paid_equivalent_cost_usd: Decimal = Decimal("0"),
) -> AuditLog:
    """Registreer uitsluitend veilige metagegevens (nooit documenttekst of secrets)."""
    deduped_titles = list(dict.fromkeys(t.strip()[:200] for t in cited_titles if t.strip()))[:10]
    entry = AuditLog(
        user_id=user_id,
        username=username[:64],
        role=role[:32],
        action=action[:32],
        status=status[:32],
        search_mode=search_mode[:16] if search_mode else None,
        citation_count=len(deduped_titles),
        cited_titles=deduped_titles,
        injection_alerts_count=max(0, injection_alerts_count),
        latency_ms=Decimal(f"{max(0.0, latency_ms):.2f}"),
        estimated_cost_usd=estimated_cost_usd.quantize(Decimal("0.000001")),
        paid_equivalent_cost_usd=paid_equivalent_cost_usd.quantize(Decimal("0.000001")),
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


def get_audit_summary(
    db: Session,
    *,
    log_limit: int = 25,
    feedback_limit: int = 15,
) -> AuditSummaryData:
    """Aggregeer statistieken en recente audit-/feedbackrijen voor partners."""
    total_queries = int(db.execute(select(func.count(AuditLog.id))).scalar_one())
    answered_count = int(
        db.execute(
            select(func.count(AuditLog.id)).where(AuditLog.status == "answered")
        ).scalar_one()
    )
    refused_count = int(
        db.execute(
            select(func.count(AuditLog.id)).where(AuditLog.status == "refused")
        ).scalar_one()
    )
    injection_alerts_total = int(
        db.execute(
            select(func.coalesce(func.sum(AuditLog.injection_alerts_count), 0))
        ).scalar_one()
    )
    avg_latency_raw: object = db.execute(
        select(func.coalesce(func.avg(AuditLog.latency_ms), 0))
    ).scalar_one()
    avg_latency_ms = round(float(str(avg_latency_raw)), 1)

    total_billed = Decimal(
        str(
            db.execute(
                select(func.coalesce(func.sum(AuditLog.estimated_cost_usd), 0))
            ).scalar_one()
        )
    ).quantize(Decimal("0.000001"))

    avg_paid_equiv_raw = Decimal(
        str(
            db.execute(
                select(func.coalesce(func.avg(AuditLog.paid_equivalent_cost_usd), 0))
            ).scalar_one()
        )
    )
    projected_per_1000 = (avg_paid_equiv_raw * Decimal("1000")).quantize(Decimal("0.01"))

    feedback_total = int(db.execute(select(func.count(AnswerFeedback.id))).scalar_one())
    feedback_helpful = int(
        db.execute(
            select(func.count(AnswerFeedback.id)).where(AnswerFeedback.rating == "helpful")
        ).scalar_one()
    )
    feedback_incorrect = int(
        db.execute(
            select(func.count(AnswerFeedback.id)).where(AnswerFeedback.rating == "incorrect")
        ).scalar_one()
    )

    reason_rows = db.execute(
        select(AnswerFeedback.reason, func.count(AnswerFeedback.id))
        .where(AnswerFeedback.reason.is_not(None))
        .group_by(AnswerFeedback.reason)
    ).all()
    feedback_by_reason = {str(reason): int(cnt) for reason, cnt in reason_rows if reason}

    recent_logs = list(
        db.execute(
            select(AuditLog).order_by(AuditLog.created_at.desc()).limit(log_limit)
        )
        .scalars()
        .all()
    )
    recent_feedback = list(
        db.execute(
            select(AnswerFeedback)
            .order_by(AnswerFeedback.created_at.desc())
            .limit(feedback_limit)
        )
        .scalars()
        .all()
    )

    return AuditSummaryData(
        total_queries=total_queries,
        answered_count=answered_count,
        refused_count=refused_count,
        injection_alerts_total=injection_alerts_total,
        avg_latency_ms=avg_latency_ms,
        total_billed_cost_usd=total_billed,
        projected_cost_per_1000_usd=projected_per_1000,
        feedback_total=feedback_total,
        feedback_helpful=feedback_helpful,
        feedback_incorrect=feedback_incorrect,
        feedback_by_reason=feedback_by_reason,
        recent_logs=recent_logs,
        recent_feedback=recent_feedback,
    )
