"""Tests voor automatische Nederlandse onderwerptitels (max 7 woorden)."""

from __future__ import annotations

import uuid
from collections.abc import Generator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.api import threads as threads_api
from app.chat.title_generator import (
    MAX_TITLE_WORDS,
    GeneratedThreadTitle,
    enforce_title_constraints,
    extract_deterministic_topic_title,
    generate_thread_title,
)
from app.config import get_settings
from app.db.models import ChatThread
from app.db.session import create_admin_engine
from app.providers.base import StructuredGenerationResult
from app.providers.errors import ProviderRateLimitError


class _FakeTitleProvider:
    def __init__(self, *, configured: bool = True, title: str = "", fail: bool = False) -> None:
        self._configured = configured
        self._title = title
        self._fail = fail

    def is_configured(self) -> bool:
        return self._configured

    def generate_structured(
        self,
        system_instruction: str,
        user_prompt: str,
        response_schema: type[Any],
        *,
        temperature: float = 0.0,
    ) -> StructuredGenerationResult[Any]:
        if self._fail:
            raise ProviderRateLimitError("Limiet bereikt (HTTP 429).")
        assert "ONVERTROUWDE_DATA" in user_prompt
        assert temperature == 0.0
        return StructuredGenerationResult(
            parsed=GeneratedThreadTitle(title_nl=self._title),
            raw_text="",
            input_tokens=10,
            output_tokens=5,
            thinking_tokens=0,
            model_name="fake-title-model",
        )


def _login(client: TestClient, username: str) -> str:
    settings = get_settings()
    pw_map = {
        "intern": settings.demo_intern_password.get_secret_value(),
        "accountant": settings.demo_accountant_password.get_secret_value(),
        "partner": settings.demo_partner_password.get_secret_value(),
    }
    resp = client.post(
        "/api/auth/login",
        json={"username": username, "password": pw_map[username]},
    )
    assert resp.status_code == 200
    return str(resp.json()["csrf_token"])


@pytest.fixture()
def cleanup_thread_ids() -> Generator[list[uuid.UUID], None, None]:
    ids: list[uuid.UUID] = []
    try:
        yield ids
    finally:
        if ids:
            admin_engine = create_admin_engine()
            try:
                with Session(admin_engine) as db:
                    db.execute(delete(ChatThread).where(ChatThread.id.in_(ids)))
                    db.commit()
            finally:
                admin_engine.dispose()


def test_enforce_title_constraints_caps_words_and_strips_noise() -> None:
    """Titel verliest aanhalingstekens/leestekens en is strikt maximaal 7 woorden."""
    raw = '  "Reiskostenvergoeding en thuiswerkvergoeding per kilometer in 2026 voor personeel."  '
    cleaned = enforce_title_constraints(raw)
    assert not cleaned.startswith('"')
    assert not cleaned.endswith(".")
    assert len(cleaned.split()) <= MAX_TITLE_WORDS
    assert cleaned == "Reiskostenvergoeding en thuiswerkvergoeding per kilometer in 2026"


def test_deterministic_fallback_strips_question_prefix_and_caps_words() -> None:
    """Deterministische fallback zet een lange vraag om in een kort onderwerp zonder '?'."""
    title = extract_deterministic_topic_title(
        ["Wat is de actuele reiskostenvergoeding per kilometer en thuiswerkvergoeding in 2026?"]
    )
    assert "?" not in title
    assert not title.lower().startswith("wat is")
    assert len(title.split()) <= MAX_TITLE_WORDS
    assert "reiskostenvergoeding" in title.lower()


def test_generate_thread_title_uses_llm_and_falls_back_on_429() -> None:
    """Gebruikt LLM-titel indien beschikbaar; valt veilig terug bij HTTP 429."""
    llm_title = generate_thread_title(
        [("Wat is de reiskostenvergoeding in 2026?", "De vergoeding bedraagt € 0,23/km.")],
        provider=_FakeTitleProvider(title="Reiskosten en thuiswerkvergoeding 2026."),  # type: ignore[arg-type]
    )
    assert llm_title == "Reiskosten en thuiswerkvergoeding 2026"
    assert len(llm_title.split()) <= MAX_TITLE_WORDS

    fallback_title = generate_thread_title(
        [("Vanaf welke correctiegrens is in 2026 een btw-suppletie verplicht?", "€ 1.000")],
        provider=_FakeTitleProvider(fail=True),  # type: ignore[arg-type]
    )
    assert "?" not in fallback_title
    assert len(fallback_title.split()) <= MAX_TITLE_WORDS


def test_generate_title_endpoint_updates_thread_and_enforces_rls(
    client: TestClient,
    cleanup_thread_ids: list[uuid.UUID],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /api/threads/{id}/generate-title werkt titel bij en geeft 404 aan andere rol."""
    monkeypatch.setattr(
        threads_api,
        "get_chat_provider",
        lambda _s: _FakeTitleProvider(title="BTW-suppletie grens en termijn 2026"),
    )

    thread_id = uuid.uuid4()
    cleanup_thread_ids.append(thread_id)

    # Zonder auth -> 401
    assert client.post(f"/api/threads/{thread_id}/generate-title").status_code == 401

    intern_csrf = _login(client, "intern")
    headers_intern = {"X-CSRF-Token": intern_csrf}

    create_resp = client.post(
        "/api/threads",
        headers=headers_intern,
        json={
            "id": str(thread_id),
            "title": "Vanaf welke correctiegrens is in 2026 een btw-suppletie verpl…",
            "initial_message": {
                "kind": "rag",
                "question": "Vanaf welke correctiegrens is in 2026 een btw-suppletie verplicht?",
                "payload_json": {
                    "chatResponse": {
                        "status": "answered",
                        "answer_markdown": "Vanaf € 1.000 binnen 2 weken [1].",
                        "citations": [{"title": "BTW-suppletie instructie 2026"}],
                    }
                },
            },
        },
    )
    assert create_resp.status_code == 201

    # Zonder CSRF -> 403
    assert client.post(f"/api/threads/{thread_id}/generate-title").status_code == 403

    gen_resp = client.post(
        f"/api/threads/{thread_id}/generate-title",
        headers=headers_intern,
    )
    assert gen_resp.status_code == 200
    assert gen_resp.json()["title"] == "BTW-suppletie grens en termijn 2026"
    assert len(gen_resp.json()["title"].split()) <= MAX_TITLE_WORDS

    # Partner mag de titel van intern's thread NIET wijzigen (per-user FORCE RLS)
    partner_csrf = _login(client, "partner")
    assert (
        client.post(
            f"/api/threads/{thread_id}/generate-title",
            headers={"X-CSRF-Token": partner_csrf},
        ).status_code
        == 404
    )
