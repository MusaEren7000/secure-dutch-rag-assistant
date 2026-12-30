"""Tests voor vectornormalisatie, GeminiProvider en OllamaProvider (zonder live API-calls)."""

from __future__ import annotations

import json
import math
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel

from app.providers.base import EmbedDocumentInput
from app.providers.errors import (
    ProviderConfigError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTimeoutError,
)
from app.providers.gemini import GeminiProvider
from app.providers.ollama import OllamaProvider
from app.providers.vectors import ensure_normalized_vector


class _DummyAnswer(BaseModel):
    status: str
    text: str


def _unit_vec(dim: int = 768, active: int = 0) -> list[float]:
    v = [0.0] * dim
    v[active] = 1.0
    return v


def test_ensure_normalized_vector_validates_and_rescales() -> None:
    """Vectorhelper valideert dimensie, NaN, nulvector en normaliseert indien nodig."""
    unit, was_norm = ensure_normalized_vector(_unit_vec(4, 1), 4)
    assert was_norm is True
    assert math.isclose(math.sqrt(sum(x * x for x in unit)), 1.0, abs_tol=1e-6)

    scaled, was_norm_scaled = ensure_normalized_vector([3.0, 4.0, 0.0, 0.0], 4)
    assert was_norm_scaled is False
    assert math.isclose(scaled[0], 0.6, abs_tol=1e-6)
    assert math.isclose(scaled[1], 0.8, abs_tol=1e-6)

    with pytest.raises(ProviderResponseError, match="dimensie"):
        ensure_normalized_vector([1.0, 0.0], 4)

    with pytest.raises(ProviderResponseError, match="nulvector"):
        ensure_normalized_vector([0.0, 0.0, 0.0, 0.0], 4)

    with pytest.raises(ProviderResponseError, match="NaN"):
        ensure_normalized_vector([float("nan"), 0.0, 0.0, 0.0], 4)


def test_gemini_unconfigured_raises_dutch_config_error() -> None:
    """Lege GEMINI_API_KEY geeft is_configured=False en duidelijke Nederlandse fout."""
    provider = GeminiProvider(api_key="")
    assert provider.is_configured() is False
    with pytest.raises(ProviderConfigError, match="GEMINI_API_KEY"):
        provider.embed_query("Wat is de reiskostenvergoeding?")


def test_gemini_embedding_2_batching_and_prefixes() -> None:
    """gemini-embedding-2 wikkelt elk fragment in types.Content en batcht <= 16."""
    captured_embed_calls: list[dict[str, Any]] = []

    class _FakeModels:
        def embed_content(self, **kwargs: Any) -> Any:
            captured_embed_calls.append(kwargs)
            contents = kwargs["contents"]
            if isinstance(contents, list):
                embs = [
                    SimpleNamespace(values=_unit_vec(768, i % 10))
                    for i in range(len(contents))
                ]
            else:
                embs = [SimpleNamespace(values=_unit_vec(768, 0))]
            return SimpleNamespace(embeddings=embs)

    provider = GeminiProvider(
        api_key="dummy-test-key",
        embedding_model_name="gemini-embedding-2",
        embedding_dimensions=768,
        client=SimpleNamespace(models=_FakeModels()),
        sleep_fn=lambda _s: None,
    )

    items = [EmbedDocumentInput(title=f"Doc {i}", text=f"Tekst {i}") for i in range(20)]
    batch_res = provider.embed_documents(items)
    assert len(batch_res.vectors) == 20
    assert batch_res.already_normalized is True
    assert len(captured_embed_calls) == 2
    assert len(captured_embed_calls[0]["contents"]) == 16
    assert len(captured_embed_calls[1]["contents"]) == 4
    first_item = captured_embed_calls[0]["contents"][0]
    assert isinstance(first_item, types.Content)
    assert first_item.parts is not None
    assert first_item.parts[0].text == "title: Doc 0 | text: Tekst 0"
    assert captured_embed_calls[0]["config"].output_dimensionality == 768

    q_res = provider.embed_query("BTW suppletie")
    assert len(q_res.vector) == 768
    assert captured_embed_calls[-1]["contents"] == "task: search result | query: BTW suppletie"


def test_gemini_retries_and_error_mapping() -> None:
    """Time-outs en HTTP 429 worden herhaald en vertaald; 503 herstelt bij retry."""
    sleeps: list[float] = []

    def _always_timeout(**_kwargs: Any) -> Any:
        raise httpx.ReadTimeout("timeout")

    p_timeout = GeminiProvider(
        api_key="dummy",
        max_retries=2,
        initial_backoff_seconds=0.1,
        client=SimpleNamespace(models=SimpleNamespace(embed_content=_always_timeout)),
        sleep_fn=sleeps.append,
    )
    with pytest.raises(ProviderTimeoutError, match="time-out"):
        p_timeout.embed_query("test")
    assert len(sleeps) == 2

    def _always_429(**_kwargs: Any) -> Any:
        raise genai_errors.APIError(429, {"error": {"message": "Quota exceeded"}})

    sleeps.clear()
    p_429 = GeminiProvider(
        api_key="dummy",
        max_retries=1,
        initial_backoff_seconds=0.1,
        client=SimpleNamespace(models=SimpleNamespace(embed_content=_always_429)),
        sleep_fn=sleeps.append,
    )
    with pytest.raises(ProviderRateLimitError, match="429"):
        p_429.embed_query("test")
    assert len(sleeps) == 1

    attempts = {"count": 0}

    def _flaky_503(**_kwargs: Any) -> Any:
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise genai_errors.APIError(503, {"error": {"message": "Unavailable"}})
        return SimpleNamespace(embeddings=[SimpleNamespace(values=_unit_vec(768, 2))])

    p_recover = GeminiProvider(
        api_key="dummy",
        max_retries=2,
        initial_backoff_seconds=0.1,
        client=SimpleNamespace(models=SimpleNamespace(embed_content=_flaky_503)),
        sleep_fn=lambda _s: None,
    )
    res = p_recover.embed_query("hersteltest")
    assert attempts["count"] == 2
    assert len(res.vector) == 768


def test_gemini_generate_structured_uses_no_tools_and_maps_thinking_level() -> None:
    """generate_structured geeft geen tools mee en zet minimal -> low op gemini-3.8-flash."""
    captured: dict[str, Any] = {}

    class _FakeModels:
        def generate_content(self, **kwargs: Any) -> Any:
            captured.update(kwargs)
            return SimpleNamespace(
                text='{"status":"answered","text":"Antwoord"}',
                parsed=_DummyAnswer(status="answered", text="Antwoord"),
                usage_metadata=SimpleNamespace(
                    prompt_token_count=100,
                    candidates_token_count=20,
                    thoughts_token_count=5,
                ),
            )

    provider = GeminiProvider(
        api_key="dummy",
        chat_model_name="gemini-3.8-flash",
        thinking_level="minimal",
        client=SimpleNamespace(models=_FakeModels()),
        sleep_fn=lambda _s: None,
    )
    result = provider.generate_structured("Systeem", "Vraag", _DummyAnswer)
    assert result.parsed.status == "answered"
    assert result.input_tokens == 100
    assert result.output_tokens == 20
    assert result.thinking_tokens == 5
    cfg = captured["config"]
    assert cfg.tools is None
    assert str(cfg.thinking_config.thinking_level).lower().endswith("low")


def test_ollama_embed_prefixes_matryoshka_and_chat_no_tools() -> None:
    """Ollama gebruikt Nomic-prefixes, normaliseert Matryoshka-vectors en stuurt geen tools."""
    recorded: list[tuple[str, dict[str, Any]]] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        recorded.append((request.url.path, body))
        if request.url.path == "/api/embed":
            inputs = body["input"]
            count = len(inputs) if isinstance(inputs, list) else 1
            # Geef 1024-d niet-genormaliseerde vectors terug om truncatie + normalisatie te testen.
            raw = [[2.0] + [0.0] * 1023 for _ in range(count)]
            return httpx.Response(200, json={"embeddings": raw, "prompt_eval_count": 42})
        return httpx.Response(
            200,
            json={
                "message": {"content": '{"status":"answered","text":"Lokaal antwoord"}'},
                "prompt_eval_count": 80,
                "eval_count": 15,
            },
        )

    provider = OllamaProvider(
        base_url="http://ollama.local:11434",
        embedding_model_name="nomic-embed-text-v2-moe",
        embedding_dimensions=768,
        transport=httpx.MockTransport(_handler),
        sleep_fn=lambda _s: None,
    )

    batch = provider.embed_documents([EmbedDocumentInput(title="HR", text="Verlof")])
    assert batch.already_normalized is False
    assert len(batch.vectors[0]) == 768
    assert math.isclose(batch.vectors[0][0], 1.0, abs_tol=1e-6)
    assert recorded[0][1]["input"][0].startswith("search_document: ")

    q = provider.embed_query("vakantiedagen")
    assert q.already_normalized is False
    assert len(q.vector) == 768
    assert recorded[1][1]["input"] == "search_query: vakantiedagen"

    gen = provider.generate_structured("Systeem", "Vraag", _DummyAnswer)
    assert gen.parsed.text == "Lokaal antwoord"
    assert "tools" not in recorded[2][1]


def test_ollama_timeout_and_429_retry_with_dutch_errors() -> None:
    """Ollama vertaalt time-out en 429 naar Nederlandse fouten na retries."""
    calls = {"n": 0}

    def _timeout_handler(_request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        raise httpx.ReadTimeout("timeout")

    p_timeout = OllamaProvider(
        max_retries=1,
        initial_backoff_seconds=0.05,
        transport=httpx.MockTransport(_timeout_handler),
        sleep_fn=lambda _s: None,
    )
    with pytest.raises(ProviderTimeoutError, match="time-out"):
        p_timeout.embed_query("test")
    assert calls["n"] == 2

    def _rate_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": "busy"})

    p_429 = OllamaProvider(
        max_retries=1,
        initial_backoff_seconds=0.05,
        transport=httpx.MockTransport(_rate_handler),
        sleep_fn=lambda _s: None,
    )
    with pytest.raises(ProviderRateLimitError, match="429"):
        p_429.embed_query("test")
