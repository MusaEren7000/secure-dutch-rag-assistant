"""Gedeelde pytest-fixtures voor fase 1 tests tegen echte PostgreSQL + pgvector."""

from __future__ import annotations

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient

from app.auth.seed import seed_demo_users
from app.config import clear_settings_cache
from app.db.session import reset_runtime_engine
from app.main import create_app
from app.security.limits import reset_rate_limiters


@pytest.fixture(scope="session", autouse=True)
def _ensure_seeded_users() -> Generator[None, None, None]:
    """Zorg dat de drie fictieve demo-gebruikers bestaan tijdens de testrun."""
    clear_settings_cache()
    seed_demo_users()
    yield
    reset_runtime_engine()


@pytest.fixture(autouse=True)
def _reset_limiters_per_test() -> Generator[None, None, None]:
    """Voorkom kruisvervuiling van in-memory rate limiters tussen opeenvolgende tests."""
    reset_rate_limiters()
    yield


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    """Geef een schone FastAPI TestClient zonder gedeelde cookies."""
    clear_settings_cache()
    reset_rate_limiters()
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
