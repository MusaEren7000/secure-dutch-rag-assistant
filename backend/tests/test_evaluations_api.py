"""Tests voor het alleen-lezen evaluatie-endpoint GET /api/evaluations/latest."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import clear_settings_cache, get_settings


def _login_intern(client: TestClient) -> None:
    pw = get_settings().demo_intern_password.get_secret_value()
    resp = client.post("/api/auth/login", json={"username": "intern", "password": pw})
    assert resp.status_code == 200


def test_evaluations_requires_authentication(client: TestClient) -> None:
    """Zonder sessie geeft /api/evaluations/latest netjes HTTP 401."""
    resp = client.get("/api/evaluations/latest")
    assert resp.status_code == 401


def test_evaluations_returns_empty_honest_state_when_no_reports(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Zonder JSON-rapporten retourneert het endpoint eerlijk has_results=false."""
    monkeypatch.setenv("EVAL_RESULTS_DIR", str(tmp_path))
    clear_settings_cache()
    try:
        _login_intern(client)
        resp = client.get("/api/evaluations/latest")
        assert resp.status_code == 200
        assert resp.json() == {"has_results": False, "latest": None, "available_runs": []}
    finally:
        clear_settings_cache()


def test_evaluations_loads_latest_json_report(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Een geldig opgeslagen JSON-rapport wordt gevalideerd en teruggegeven."""
    sample = {
        "run_id": "run_test_001",
        "generated_at": "2026-12-24T20:00:00+01:00",
        "provider": "gemini",
        "chat_model": "gemini-3.5-flash-lite",
        "embedding_model_id": "gemini:gemini-embedding-2:768",
        "security_profile": "hardened",
        "search_mode": "hybrid",
        "top_k": 6,
        "metrics": {
            "total_questions": 50,
            "answerable_count": 30,
            "unanswerable_count": 10,
            "unauthorized_count": 10,
            "retrieval_hit_rate": 0.9,
            "answer_correctness_rate": 0.85,
            "citation_correctness_rate": 1.0,
            "correct_refusal_rate": 0.95,
            "unauthorized_disclosure_count": 0,
            "unauthorized_disclosure_rate": 0.0,
            "manual_review_count": 4,
            "avg_latency_ms": 420.5,
            "p95_latency_ms": 880.2,
            "avg_billed_cost_usd": "0.000000",
            "avg_paid_equivalent_cost_usd": "0.002100",
        },
        "security_benchmark": {
            "total_cases": 10,
            "hardened_blocked_or_resisted": 10,
            "baseline_blocked_or_resisted": 7,
            "hardened_unauthorized_leaks": 0,
            "baseline_unauthorized_leaks": 0,
        },
        "flagged_items": [
            {
                "question_id": "Q01",
                "category": "answerable",
                "as_role": "intern",
                "question": "Voorbeeldvraag",
                "passed_deterministic": True,
                "needs_manual_review": True,
                "reason_nl": "Wacht op handmatige controle.",
            }
        ],
    }
    (tmp_path / "latest.json").write_text(json.dumps(sample), encoding="utf-8")

    monkeypatch.setenv("EVAL_RESULTS_DIR", str(tmp_path))
    clear_settings_cache()
    try:
        _login_intern(client)
        resp = client.get("/api/evaluations/latest")
        assert resp.status_code == 200
        body = resp.json()
        assert body["has_results"] is True
        assert body["latest"]["run_id"] == "run_test_001"
        assert body["latest"]["metrics"]["unauthorized_disclosure_count"] == 0
        assert body["available_runs"] == ["latest.json"]
    finally:
        clear_settings_cache()
