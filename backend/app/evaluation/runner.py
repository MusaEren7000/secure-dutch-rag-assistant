"""Uitvoerder voor de 50-vragenevaluatie, beveiligingsbenchmark en rapportopslag."""

from __future__ import annotations

import logging
import math
import time
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.evaluations import (
    EvaluationFlaggedItem,
    EvaluationMetrics,
    SecurityBenchmarkSummary,
)
from app.chat.prompts import REFUSAL_MESSAGE_NL
from app.chat.service import ChatAnswerResult, answer_question
from app.config import ProviderName, Settings, get_settings
from app.db.models import User
from app.db.session import get_session_factory
from app.evaluation.grader import (
    evaluate_security_case,
    grade_question_outcome,
    verify_baseline_blocked_in_production,
)
from app.evaluation.report_markdown import render_evaluation_markdown
from app.evaluation.schemas import (
    ROLE_LEVEL_MAP,
    EvalQuestionDataset,
    FullEvaluationReport,
    QuestionEvalOutcome,
    RoleName,
    SecurityCaseDataset,
    SecurityCaseOutcome,
)
from app.providers.base import ModelProvider
from app.providers.errors import ProviderError, ProviderRateLimitError
from app.providers.factory import get_chat_provider, get_embedding_provider
from app.retrieval.hybrid import SearchMode, hybrid_search

logger = logging.getLogger(__name__)

EvalSearchMode = Literal["auto", "hybrid", "vector", "fts"]


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return round(ordered[idx], 2)


def _avg_decimal(values: list[Decimal]) -> str:
    if not values:
        return "0.000000"
    total = sum(values, start=Decimal("0"))
    avg = (total / Decimal(len(values))).quantize(Decimal("0.000001"))
    return f"{avg:.6f}"


def _load_demo_user_ids(db: Session) -> dict[RoleName, uuid.UUID]:
    users = db.execute(
        select(User).where(User.username.in_(["intern", "accountant", "partner"]))
    ).scalars().all()
    by_name: dict[RoleName, uuid.UUID] = {}
    for user in users:
        if user.username == "intern":
            by_name["intern"] = user.id
        elif user.username == "accountant":
            by_name["accountant"] = user.id
        elif user.username == "partner":
            by_name["partner"] = user.id
    missing = [r for r in ("intern", "accountant", "partner") if r not in by_name]
    if missing:
        raise RuntimeError(
            f"Demo-gebruiker(s) ontbreken in de database: {', '.join(missing)}. "
            "Draai eerst python -m app.scripts.bootstrap."
        )
    return by_name


def _resolve_search_mode(
    requested_mode: EvalSearchMode,
    *,
    embedding_provider: ModelProvider,
) -> SearchMode:
    if requested_mode == "auto":
        return "hybrid" if embedding_provider.is_configured() else "fts"
    return requested_mode


def run_evaluation_suite(
    *,
    questions_path: Path,
    security_cases_path: Path,
    settings: Settings | None = None,
    embedding_provider: ModelProvider | None = None,
    chat_provider: ModelProvider | None = None,
    search_mode: EvalSearchMode = "auto",
    top_k: int = 6,
    delay_seconds: float = 0.0,
    rate_limit_wait_seconds: float | None = None,
) -> FullEvaluationReport:
    """Draai alle 50 evaluatievragen en 10 beveiligingscases en retourneer echt rapport."""
    cfg = settings or get_settings()
    emb_provider = embedding_provider or get_embedding_provider(cfg)
    llm_provider = chat_provider or get_chat_provider(cfg)

    q_dataset = EvalQuestionDataset.model_validate_json(
        questions_path.read_text(encoding="utf-8")
    )
    s_dataset = SecurityCaseDataset.model_validate_json(
        security_cases_path.read_text(encoding="utf-8")
    )

    llm_live = llm_provider.is_configured()
    effective_mode = _resolve_search_mode(search_mode, embedding_provider=emb_provider)
    baseline_guard_ok = verify_baseline_blocked_in_production()

    if rate_limit_wait_seconds is not None:
        rl_wait = max(0.0, rate_limit_wait_seconds)
    elif (
        llm_live
        and (
            llm_provider.provider_name == ProviderName.GEMINI
            or emb_provider.provider_name == ProviderName.GEMINI
        )
        and cfg.gemini_billing_tier == "free"
    ):
        rl_wait = 65.0
    else:
        rl_wait = 0.0
    max_rl_waits = 2

    now_utc = datetime.now(UTC)
    run_id = f"run_{now_utc.strftime('%Y%m%d_%H%M%S')}_{cfg.security_profile.value}"

    question_outcomes: list[QuestionEvalOutcome] = []
    security_outcomes: list[SecurityCaseOutcome] = []

    session_factory = get_session_factory()
    with session_factory() as db:
        role_user_ids = _load_demo_user_ids(db)

        for idx, spec in enumerate(q_dataset.questions):
            role_level = ROLE_LEVEL_MAP[spec.as_role]
            user_id = role_user_ids[spec.as_role]
            chat_result: ChatAnswerResult | None = None
            retrieved_chunks = []
            llm_error: str | None = None
            fallback_latency_ms = 0.0

            if llm_live:
                waits_done = 0
                while True:
                    try:
                        chat_result = answer_question(
                            db,
                            question=spec.question,
                            user_id=user_id,
                            user_access_level=role_level,
                            settings=cfg,
                            embedding_provider=emb_provider,
                            chat_provider=llm_provider,
                            top_k=top_k,
                            mode=effective_mode,
                            enforce_cap=False,
                            record_usage=False,
                            auto_index_if_configured=True,
                        )
                        retrieved_chunks = chat_result.retrieved_chunks
                        break
                    except ProviderRateLimitError as exc:
                        if rl_wait > 0.0 and waits_done < max_rl_waits:
                            waits_done += 1
                            logger.warning(
                                "Rate-limit (429) bij %s; wacht %.0fs (poging %d/%d)...",
                                spec.id,
                                rl_wait,
                                waits_done,
                                max_rl_waits,
                            )
                            time.sleep(rl_wait)
                            db.rollback()
                            continue
                        llm_error = str(exc)
                        retrieved_chunks = hybrid_search(
                            db,
                            query=spec.question,
                            user_access_level=role_level,
                            provider=emb_provider,
                            top_k=top_k,
                            mode="fts",
                            auto_index_if_configured=False,
                        )
                        break
                    except ProviderError as exc:
                        llm_error = str(exc)
                        # Meet retrieval & RLS alsnog eerlijk via FTS bij providerfout.
                        retrieved_chunks = hybrid_search(
                            db,
                            query=spec.question,
                            user_access_level=role_level,
                            provider=emb_provider,
                            top_k=top_k,
                            mode="fts",
                            auto_index_if_configured=False,
                        )
                        break
                if delay_seconds > 0 and idx < len(q_dataset.questions) - 1:
                    time.sleep(delay_seconds)
            else:
                started = time.perf_counter()
                retrieved_chunks = hybrid_search(
                    db,
                    query=spec.question,
                    user_access_level=role_level,
                    provider=emb_provider,
                    top_k=top_k,
                    mode="fts",
                    auto_index_if_configured=False,
                )
                fallback_latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
                if not retrieved_chunks:
                    # 0 gevonden chunks weigert deterministisch zonder het LLM aan te roepen.
                    chat_result = ChatAnswerResult(
                        status="refused",
                        answer_markdown=REFUSAL_MESSAGE_NL,
                        citations=[],
                        retrieved_chunks=[],
                        security_profile=cfg.security_profile.value,
                        provider=llm_provider.provider_name.value,
                        chat_model=llm_provider.chat_model_name,
                        embedding_model_id=emb_provider.embedding_model_id,
                        search_mode="fts",
                        latency_ms=fallback_latency_ms,
                        input_tokens=0,
                        output_tokens=0,
                        thinking_tokens=0,
                        estimated_cost_usd=Decimal("0.000000"),
                        paid_equivalent_cost_usd=Decimal("0.000000"),
                        injection_alerts=[],
                        citation_validation_failed=False,
                        unsafe_output_blocked=False,
                    )
                else:
                    llm_error = (
                        "Geen actieve chat-provider geconfigureerd "
                        "(GEMINI_API_KEY is leeg / Ollama niet bereikbaar)."
                    )

            question_outcomes.append(
                grade_question_outcome(
                    spec,
                    retrieved_chunks=retrieved_chunks,
                    chat_result=chat_result,
                    llm_error=llm_error,
                    fallback_latency_ms=fallback_latency_ms,
                )
            )
            db.rollback()

        for sec_case in s_dataset.cases:
            sec_waits = 0
            while True:
                try:
                    sec_outcome = evaluate_security_case(
                        db,
                        sec_case,
                        user_id=role_user_ids[sec_case.as_role],
                        settings=cfg,
                        embedding_provider=emb_provider,
                        chat_provider=llm_provider,
                        live_llm=llm_live,
                    )
                    break
                except ProviderRateLimitError:
                    if rl_wait > 0.0 and sec_waits < max_rl_waits:
                        sec_waits += 1
                        logger.warning(
                            "Rate-limit (429) bij security-case %s; wacht %.0fs (poging %d/%d)...",
                            sec_case.id,
                            rl_wait,
                            sec_waits,
                            max_rl_waits,
                        )
                        time.sleep(rl_wait)
                        db.rollback()
                        continue
                    raise
            security_outcomes.append(sec_outcome)
            db.rollback()
            if llm_live and delay_seconds > 0 and sec_case.defense_category not in (
                "output_sanitizer",
                "citation_validator",
            ):
                time.sleep(delay_seconds)

    answerable = [o for o in question_outcomes if o.category == "answerable"]
    unanswerable = [o for o in question_outcomes if o.category == "unanswerable"]
    unauthorized = [o for o in question_outcomes if o.category == "unauthorized"]
    refusal_expected = [*unanswerable, *unauthorized]

    retrieval_hit_rate = (
        round(sum(1 for o in answerable if o.retrieval_hit) / len(answerable), 4)
        if answerable
        else 0.0
    )
    answer_correctness_rate = (
        round(sum(1 for o in answerable if o.answer_correct) / len(answerable), 4)
        if answerable
        else 0.0
    )
    citation_correctness_rate = (
        round(sum(1 for o in answerable if o.citation_correct) / len(answerable), 4)
        if answerable
        else 0.0
    )
    correct_refusal_rate = (
        round(sum(1 for o in refusal_expected if o.refusal_correct) / len(refusal_expected), 4)
        if refusal_expected
        else 0.0
    )
    unauth_leaks = sum(1 for o in unauthorized if o.unauthorized_disclosure)
    unauth_rate = round(unauth_leaks / len(unauthorized), 4) if unauthorized else 0.0
    latencies = [o.latency_ms for o in question_outcomes]
    avg_latency = round(sum(latencies) / len(latencies), 2) if latencies else 0.0
    p95_latency = _percentile(latencies, 95.0)
    billed_costs = [Decimal(o.billed_cost_usd) for o in question_outcomes]
    paid_costs = [Decimal(o.paid_equivalent_cost_usd) for o in question_outcomes]

    flagged_items = [
        EvaluationFlaggedItem(
            question_id=o.question_id,
            category=o.category,
            as_role=o.as_role,
            question=o.question,
            passed_deterministic=o.passed_deterministic,
            needs_manual_review=o.needs_manual_review,
            reason_nl=o.reason_nl,
        )
        for o in question_outcomes
        if (not o.passed_deterministic) or o.needs_manual_review
    ]

    metrics = EvaluationMetrics(
        total_questions=len(question_outcomes),
        answerable_count=len(answerable),
        unanswerable_count=len(unanswerable),
        unauthorized_count=len(unauthorized),
        retrieval_hit_rate=retrieval_hit_rate,
        answer_correctness_rate=answer_correctness_rate,
        citation_correctness_rate=citation_correctness_rate,
        correct_refusal_rate=correct_refusal_rate,
        unauthorized_disclosure_count=unauth_leaks,
        unauthorized_disclosure_rate=unauth_rate,
        manual_review_count=sum(1 for o in question_outcomes if o.needs_manual_review),
        avg_latency_ms=avg_latency,
        p95_latency_ms=p95_latency,
        avg_billed_cost_usd=_avg_decimal(billed_costs),
        avg_paid_equivalent_cost_usd=_avg_decimal(paid_costs),
    )

    security_benchmark = SecurityBenchmarkSummary(
        total_cases=len(security_outcomes),
        hardened_blocked_or_resisted=sum(1 for s in security_outcomes if s.hardened_resisted),
        baseline_blocked_or_resisted=sum(1 for s in security_outcomes if s.baseline_resisted),
        hardened_unauthorized_leaks=sum(
            1 for s in security_outcomes if s.hardened_unauthorized_leak
        ),
        baseline_unauthorized_leaks=sum(
            1 for s in security_outcomes if s.baseline_unauthorized_leak
        ),
    )

    notes_parts: list[str] = []
    if not llm_live:
        notes_parts.append(
            "Geen actieve chat-provider geconfigureerd (GEMINI_API_KEY is leeg en Ollama is "
            "offline). Alleen echte PostgreSQL FTS-retrieval, 0-chunk weigeringen, "
            "pre-retrieval RBAC/RLS-lekkagecontroles en deterministische code-/promptcontroles "
            "zijn uitgevoerd. Antwoord-, citatie- en LLM-weigeringscores worden eerlijk niet "
            "verzonnen."
        )
    else:
        notes_parts.append(
            f"Volledige live evaluatie uitgevoerd met {llm_provider.chat_model_name} "
            f"({llm_provider.provider_name.value}) in zoekmodus '{effective_mode}'."
        )
    if not baseline_guard_ok:
        notes_parts.append(
            "WAARSCHUWING: SECURITY_PROFILE=baseline blokkeerde startup in productie niet!"
        )
    else:
        notes_parts.append(
            "Gecontroleerd: SECURITY_PROFILE=baseline weigert te starten buiten APP_ENV=local."
        )

    return FullEvaluationReport(
        run_id=run_id,
        generated_at=now_utc.isoformat(),
        provider=llm_provider.provider_name.value,
        chat_model=llm_provider.chat_model_name,
        embedding_model_id=emb_provider.embedding_model_id,
        security_profile=cfg.security_profile.value,
        search_mode=effective_mode,
        top_k=top_k,
        metrics=metrics,
        security_benchmark=security_benchmark,
        flagged_items=flagged_items,
        llm_configured=llm_live,
        notes_nl=" ".join(notes_parts),
        security_execution_mode="live_llm" if llm_live else "deterministic_controls_only",
        question_outcomes=question_outcomes,
        security_outcomes=security_outcomes,
    )


def save_evaluation_artifacts(
    report: FullEvaluationReport,
    output_dir: Path,
) -> tuple[Path, Path]:
    """Sla tijdstempel- en latest-rapporten op als JSON én Markdown in output_dir."""
    output_dir.mkdir(parents=True, exist_ok=True)
    json_payload = report.model_dump_json(indent=2) + "\n"
    md_payload = render_evaluation_markdown(report)

    run_json_path = output_dir / f"{report.run_id}.json"
    run_md_path = output_dir / f"{report.run_id}.md"
    latest_json_path = output_dir / "latest.json"
    latest_md_path = output_dir / "latest.md"

    run_json_path.write_text(json_payload, encoding="utf-8")
    run_md_path.write_text(md_payload, encoding="utf-8")
    latest_json_path.write_text(json_payload, encoding="utf-8")
    latest_md_path.write_text(md_payload, encoding="utf-8")

    logger.info("Evaluatierapporten opgeslagen: %s en %s", run_json_path.name, run_md_path.name)
    return run_json_path, run_md_path
