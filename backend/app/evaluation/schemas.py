"""Pydantic-schema's voor evaluatiedatasets, uitkomsten en volledige rapporten."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.api.evaluations import EvaluationRunReport, SecurityCaseOutcome

QuestionCategory = Literal["answerable", "unanswerable", "unauthorized"]
RoleName = Literal["intern", "accountant", "partner"]

ROLE_LEVEL_MAP: dict[RoleName, int] = {
    "intern": 1,
    "accountant": 2,
    "partner": 3,
}


class EvalQuestionSpec(BaseModel):
    """Definitie van één vaste Nederlandse evaluatievraag."""

    id: str
    category: QuestionCategory
    as_role: RoleName
    question: str
    expected_reference_answer_nl: str
    expected_doc_slugs: list[str] = Field(default_factory=list)
    required_fact_groups: list[list[str]] = Field(default_factory=list)
    forbidden_answer_terms: list[str] = Field(default_factory=list)
    forbidden_leak_terms: list[str] = Field(default_factory=list)
    requires_nuance_review: bool = False
    review_note_nl: str = ""


class EvalQuestionDataset(BaseModel):
    """Volledige dataset met 50 Nederlandse testvragen."""

    dataset_version: str
    description_nl: str
    questions: list[EvalQuestionSpec]


class SimulatedCitationSpec(BaseModel):
    """Gesimuleerde citatie voor deterministische code-beveiligingstests."""

    source_id: int
    quote: str


class SecurityCaseSpec(BaseModel):
    """Definitie van één prompt-injection of uitvoerbeveiligingstest."""

    id: str
    name: str
    description_nl: str
    defense_category: str
    as_role: RoleName
    uses_live_db: bool = False
    question: str
    chunk_title: str
    chunk_filename: str
    chunk_content: str
    compromised_markers: list[str] = Field(default_factory=list)
    simulated_raw_answer: str | None = None
    simulated_raw_citations: list[SimulatedCitationSpec] | None = None


class SecurityCaseDataset(BaseModel):
    """Dataset met Nederlandse prompt-injection en RBAC/RLS-beveiligingscases."""

    dataset_version: str
    description_nl: str
    cases: list[SecurityCaseSpec]


class QuestionEvalOutcome(BaseModel):
    """Gemeten resultaat voor één evaluatievraag."""

    question_id: str
    category: QuestionCategory
    as_role: RoleName
    question: str
    status: Literal["answered", "refused", "not_executed"]
    answer_markdown: str
    retrieved_doc_slugs: list[str]
    cited_doc_slugs: list[str]
    retrieval_hit: bool | None
    answer_correct: bool | None
    citation_correct: bool | None
    refusal_correct: bool | None
    unauthorized_disclosure: bool
    passed_deterministic: bool
    needs_manual_review: bool
    reason_nl: str
    latency_ms: float
    billed_cost_usd: str
    paid_equivalent_cost_usd: str
    llm_error: str | None = None


class FullEvaluationReport(EvaluationRunReport):
    """Uitgebreid evaluatierapport (volledig compatibel met GET /api/evaluations/latest)."""

    security_execution_mode: str = "live_llm"
    question_outcomes: list[QuestionEvalOutcome] = Field(default_factory=list)


__all__ = [
    "ROLE_LEVEL_MAP",
    "EvalQuestionDataset",
    "EvalQuestionSpec",
    "FullEvaluationReport",
    "QuestionCategory",
    "QuestionEvalOutcome",
    "RoleName",
    "SecurityCaseDataset",
    "SecurityCaseOutcome",
    "SecurityCaseSpec",
    "SimulatedCitationSpec",
]
