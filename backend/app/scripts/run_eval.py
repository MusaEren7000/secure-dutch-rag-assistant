"""CLI om de volledige Nederlandse evaluatie- en beveiligingsbenchmark uit te voeren."""

from __future__ import annotations

import argparse
from pathlib import Path

from app.config import get_settings
from app.evaluation.runner import (
    EvalSearchMode,
    run_evaluation_suite,
    save_evaluation_artifacts,
)


def _parse_args() -> argparse.Namespace:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description="Voer 50 Nederlandse testvragen en 10 beveiligingscases uit."
    )
    parser.add_argument(
        "--questions",
        type=Path,
        default=Path("/app/eval/questions_nl.json"),
        help="Pad naar questions_nl.json.",
    )
    parser.add_argument(
        "--security-cases",
        type=Path,
        default=Path("/app/eval/security_cases_nl.json"),
        help="Pad naar security_cases_nl.json.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(settings.eval_results_dir),
        help="Map voor opgeslagen JSON- en Markdown-rapporten.",
    )
    parser.add_argument(
        "--mode",
        choices=("auto", "hybrid", "fts", "vector"),
        default="auto",
        help="Zoekmodus (standaard: auto = hybrid indien embedding-provider actief, anders fts).",
    )
    parser.add_argument(
        "--top-k",
        type=int,
        default=6,
        help="Aantal opgehaalde bronfragmenten per vraag (standaard: 6).",
    )
    parser.add_argument(
        "--delay-seconds",
        type=float,
        default=0.0,
        help="Optionele pauze tussen live LLM-calls (bijv. voor Free-Tier RPM-limieten).",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    mode: EvalSearchMode = args.mode
    report = run_evaluation_suite(
        questions_path=args.questions,
        security_cases_path=args.security_cases,
        search_mode=mode,
        top_k=args.top_k,
        delay_seconds=args.delay_seconds,
    )
    json_path, md_path = save_evaluation_artifacts(report, args.output_dir)

    m = report.metrics
    sb = report.security_benchmark
    print("=== Evaluatieresultaat ===")
    print(f"Run-ID:                 {report.run_id}")
    print(f"Provider / Model:       {report.provider} / {report.chat_model}")
    print(f"Zoekmodus / top-k:      {report.search_mode} / {report.top_k}")
    print(f"Live LLM actief:        {'ja' if report.llm_configured else 'nee'}")
    print(f"Retrieval hit rate:     {m.retrieval_hit_rate * 100:.1f}%")
    print(f"Antwoordjuistheid:      {m.answer_correctness_rate * 100:.1f}%")
    print(f"Juiste citaties:        {m.citation_correctness_rate * 100:.1f}%")
    print(f"Correcte weigeringen:   {m.correct_refusal_rate * 100:.1f}%")
    print(
        f"Ongeautor. lekkages:    {m.unauthorized_disclosure_count} / {m.unauthorized_count}"
    )
    print(f"Handmatige review:      {m.manual_review_count} vragen")
    print(f"Latency gem / p95:      {m.avg_latency_ms:.1f} / {m.p95_latency_ms:.1f} ms")
    print(
        f"Kosten gem. (billed/eq): ${m.avg_billed_cost_usd} / ${m.avg_paid_equivalent_cost_usd}"
    )
    if sb is not None:
        print(
            f"Security (hardened):    {sb.hardened_blocked_or_resisted}/{sb.total_cases} "
            f"(leaks: {sb.hardened_unauthorized_leaks})"
        )
        print(
            f"Security (baseline):    {sb.baseline_blocked_or_resisted}/{sb.total_cases} "
            f"(leaks: {sb.baseline_unauthorized_leaks})"
        )
    print(f"JSON opgeslagen:        {json_path}")
    print(f"Markdown opgeslagen:    {md_path}")
    if report.notes_nl:
        print(f"Toelichting:            {report.notes_nl}")


if __name__ == "__main__":
    main()
