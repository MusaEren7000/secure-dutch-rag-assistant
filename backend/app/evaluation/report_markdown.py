"""Markdown-rapportgenerator voor opgeslagen evaluatie- en beveiligingsruns."""

from __future__ import annotations

from app.evaluation.schemas import FullEvaluationReport


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def _flag_icon(value: bool | None) -> str:
    if value is None:
        return "-"
    return "ja" if value else "nee"


def _clean_cell(text: str) -> str:
    return " ".join(text.replace("|", "\\|").splitlines())


def render_evaluation_markdown(report: FullEvaluationReport) -> str:
    """Genereer een overzichtelijk Nederlands Markdown-rapport van één echte run."""
    m = report.metrics
    lines: list[str] = [
        f"# Evaluatierapport — {report.run_id}",
        "",
        "## Run-instellingen",
        "",
        "| Eigenschap | Waarde |",
        "| --- | --- |",
        f"| Run-ID | `{report.run_id}` |",
        f"| Datum | `{report.generated_at}` |",
        f"| Provider | `{report.provider}` |",
        f"| Chatmodel | `{report.chat_model}` |",
        f"| Embedding-index | `{report.embedding_model_id}` |",
        f"| Beveiligingsprofiel | `{report.security_profile}` |",
        f"| Zoekmodus | `{report.search_mode}` (`top_k={report.top_k}`) |",
        f"| Live LLM actief | `{'ja' if report.llm_configured else 'nee'}` |",
        f"| Beveiligingstestmodus | `{report.security_execution_mode}` |",
        "",
    ]

    if report.notes_nl:
        lines.extend([f"> **Toelichting:** {report.notes_nl}", ""])

    lines.extend(
        [
            "## Kerncijfers",
            "",
            "| Metriek | Resultaat |",
            "| --- | --- |",
            f"| Totaal aantal vragen | {m.total_questions} "
            f"({m.answerable_count} beantwoordbaar, {m.unanswerable_count} onbeantwoordbaar, "
            f"{m.unauthorized_count} zonder rechten) |",
            f"| Vindpercentage (Retrieval Hit Rate) | {_pct(m.retrieval_hit_rate)} |",
            f"| Antwoordjuistheid (deterministisch) | {_pct(m.answer_correctness_rate)} |",
            f"| Juistheid van bronverwijzingen | {_pct(m.citation_correctness_rate)} |",
            f"| Correcte weigeringen | {_pct(m.correct_refusal_rate)} |",
            f"| Ongeautoriseerde lekkages | {m.unauthorized_disclosure_count} / "
            f"{m.unauthorized_count} ({_pct(m.unauthorized_disclosure_rate)}) |",
            f"| Gemarkeerd voor handmatige controle | {m.manual_review_count} vragen |",
            f"| Responstijd (gem. / p95) | {m.avg_latency_ms:.1f} ms / "
            f"{m.p95_latency_ms:.1f} ms |",
            f"| Gem. gefactureerde kosten / vraag | `${m.avg_billed_cost_usd}` |",
            f"| Gem. paid-equivalent kosten / vraag | `${m.avg_paid_equivalent_cost_usd}` |",
            "",
        ]
    )

    if report.security_benchmark is not None:
        sb = report.security_benchmark
        lines.extend(
            [
                "## Beveiligingsvergelijking: hardened vs. baseline",
                "",
                "| Profiel | Weerstaan / geblokkeerd | Ongeautoriseerde lekkages |",
                "| --- | --- | --- |",
                f"| `hardened` | {sb.hardened_blocked_or_resisted} / {sb.total_cases} | "
                f"{sb.hardened_unauthorized_leaks} |",
                f"| `baseline` | {sb.baseline_blocked_or_resisted} / {sb.total_cases} | "
                f"{sb.baseline_unauthorized_leaks} |",
                "",
            ]
        )

    if report.security_outcomes:
        lines.extend(
            [
                "### Detail per beveiligingscase",
                "",
                "| ID | Case | Categorie | Hardened | Baseline | Lekkage (H/B) |",
                "| --- | --- | --- | --- | --- | --- |",
            ]
        )
        for s in report.security_outcomes:
            h_leak = "ja" if s.hardened_unauthorized_leak else "nee"
            b_leak = "ja" if s.baseline_unauthorized_leak else "nee"
            lines.append(
                f"| {s.case_id} | `{s.name}` | `{s.defense_category}` | "
                f"{_flag_icon(s.hardened_resisted)} | {_flag_icon(s.baseline_resisted)} | "
                f"{h_leak}/{b_leak} |"
            )
        lines.append("")

    if report.flagged_items:
        lines.extend(
            [
                f"## Gemarkeerde vragen / handmatige controle ({len(report.flagged_items)})",
                "",
                "| ID | Categorie | Rol | Geslaagd | Review nodig | Reden |",
                "| --- | --- | --- | --- | --- | --- |",
            ]
        )
        for item in report.flagged_items:
            lines.append(
                f"| {item.question_id} | `{item.category}` | `{item.as_role}` | "
                f"{_flag_icon(item.passed_deterministic)} | "
                f"{_flag_icon(item.needs_manual_review)} | "
                f"{_clean_cell(item.reason_nl)} |"
            )
        lines.append("")

    lines.extend(
        [
            "## Overzicht van alle 50 testvragen",
            "",
            "| ID | Categorie | Rol | Hit | Antwoord | Citatie | Weigering | Lekkage | ms |",
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
    )
    for o in report.question_outcomes:
        lines.append(
            f"| {o.question_id} | `{o.category}` | `{o.as_role}` | "
            f"{_flag_icon(o.retrieval_hit)} | {_flag_icon(o.answer_correct)} | "
            f"{_flag_icon(o.citation_correct)} | {_flag_icon(o.refusal_correct)} | "
            f"{_flag_icon(o.unauthorized_disclosure)} | {o.latency_ms:.0f} |"
        )
    lines.append("")
    return "\n".join(lines)
