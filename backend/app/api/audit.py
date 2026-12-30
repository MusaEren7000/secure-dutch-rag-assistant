"""Alleen-lezen audit- en gebruiksoverzicht uitsluitend voor partners."""

from __future__ import annotations

import csv
import io
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.service import get_audit_summary
from app.auth.dependencies import AuthenticatedContext, get_rls_db, require_min_role
from app.config import UserRole
from app.db.models import AuditLog

router = APIRouter(prefix="/api/audit", tags=["audit"])


class AuditLogItem(BaseModel):
    """Veilige auditregel zonder documenttekst of geheimen."""

    id: uuid.UUID
    username: str
    role: str
    action: str
    status: str
    search_mode: str | None
    citation_count: int
    cited_titles: list[str]
    injection_alerts_count: int
    latency_ms: float
    estimated_cost_usd: str
    paid_equivalent_cost_usd: str
    created_at: str


class FeedbackItem(BaseModel):
    """Recente feedbackregel voor de partner-review."""

    id: uuid.UUID
    username: str
    role: str
    rating: str
    reason: str | None
    question_preview: str
    cited_titles: list[str]
    created_at: str


class AuditSummaryResponse(BaseModel):
    """Volledig compliance-, kosten- en feedbackoverzicht voor partners."""

    total_queries: int
    answered_count: int
    refused_count: int
    injection_alerts_total: int
    avg_latency_ms: float
    total_billed_cost_usd: str
    projected_cost_per_1000_usd: str
    feedback_total: int
    feedback_helpful: int
    feedback_incorrect: int
    feedback_by_reason: dict[str, int]
    recent_logs: list[AuditLogItem]
    recent_feedback: list[FeedbackItem]


@router.get("/summary", response_model=AuditSummaryResponse)
def audit_summary_endpoint(
    _partner_ctx: AuthenticatedContext = Depends(require_min_role(UserRole.PARTNER)),
    db: Session = Depends(get_rls_db),
) -> AuditSummaryResponse:
    """Geef compliance-auditlog, kostenprognose en feedbackoverzicht (alleen partners)."""
    summary = get_audit_summary(db)
    return AuditSummaryResponse(
        total_queries=summary.total_queries,
        answered_count=summary.answered_count,
        refused_count=summary.refused_count,
        injection_alerts_total=summary.injection_alerts_total,
        avg_latency_ms=summary.avg_latency_ms,
        total_billed_cost_usd=f"{summary.total_billed_cost_usd:.6f}",
        projected_cost_per_1000_usd=f"{summary.projected_cost_per_1000_usd:.2f}",
        feedback_total=summary.feedback_total,
        feedback_helpful=summary.feedback_helpful,
        feedback_incorrect=summary.feedback_incorrect,
        feedback_by_reason=summary.feedback_by_reason,
        recent_logs=[
            AuditLogItem(
                id=row.id,
                username=row.username,
                role=row.role,
                action=row.action,
                status=row.status,
                search_mode=row.search_mode,
                citation_count=row.citation_count,
                cited_titles=list(row.cited_titles or []),
                injection_alerts_count=row.injection_alerts_count,
                latency_ms=float(row.latency_ms),
                estimated_cost_usd=f"{row.estimated_cost_usd:.6f}",
                paid_equivalent_cost_usd=f"{row.paid_equivalent_cost_usd:.6f}",
                created_at=row.created_at.isoformat(),
            )
            for row in summary.recent_logs
        ],
        recent_feedback=[
            FeedbackItem(
                id=fb.id,
                username=fb.username,
                role=fb.role,
                rating=fb.rating,
                reason=fb.reason,
                question_preview=fb.question_preview,
                cited_titles=list(fb.cited_titles or []),
                created_at=fb.created_at.isoformat(),
            )
            for fb in summary.recent_feedback
        ],
    )


def _safe_csv_cell(value: object) -> str:
    """Neutraliseer CSV formula-injection (=, +, -, @, tab) en regeleinden."""
    text = "" if value is None else str(value)
    text = text.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    if text and text[0] in ("=", "+", "-", "@", "\t"):
        return "'" + text
    return text


@router.get("/export.csv")
def export_audit_csv(
    _partner_ctx: AuthenticatedContext = Depends(require_min_role(UserRole.PARTNER)),
    db: Session = Depends(get_rls_db),
) -> Response:
    """Exporteer tot 1.000 recente auditregels als Excel-veilige UTF-8 CSV (alleen partners)."""
    logs = list(
        db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(1000)).all()
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "tijdstip_utc",
            "gebruikersnaam",
            "rol",
            "actie",
            "status",
            "zoekmodus",
            "aantal_bronnen",
            "geciteerde_titels",
            "injectie_alerts",
            "responstijd_ms",
            "gefactureerd_usd",
            "paid_equivalent_usd",
        ]
    )
    for row in logs:
        writer.writerow(
            [
                row.created_at.isoformat(),
                _safe_csv_cell(row.username),
                _safe_csv_cell(row.role),
                _safe_csv_cell(row.action),
                _safe_csv_cell(row.status),
                _safe_csv_cell(row.search_mode or ""),
                row.citation_count,
                _safe_csv_cell(" | ".join(row.cited_titles or [])),
                row.injection_alerts_count,
                f"{float(row.latency_ms):.2f}",
                f"{row.estimated_cost_usd:.6f}",
                f"{row.paid_equivalent_cost_usd:.6f}",
            ]
        )

    csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
    today_iso = datetime.now(UTC).strftime("%Y-%m-%d")
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="auditlog-{today_iso}.csv"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
