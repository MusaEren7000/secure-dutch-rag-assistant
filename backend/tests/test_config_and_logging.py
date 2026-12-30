"""Tests voor configuratiebeveiliging (baseline-guard) en logredactie."""

from __future__ import annotations

import json
import logging

import pytest
from pydantic import ValidationError

from app.config import AppEnv, SecurityProfile, Settings
from app.security.logging import (
    REDACTED,
    TRUNCATED_CONTENT,
    JsonLogFormatter,
    SecretRedactingFilter,
)


@pytest.mark.parametrize("env", [AppEnv.STAGING, AppEnv.PRODUCTION])
def test_baseline_refuses_to_start_outside_local(env: AppEnv) -> None:
    """SECURITY_PROFILE=baseline moet weigeren buiten APP_ENV=local."""
    with pytest.raises(ValidationError, match="baseline"):
        Settings(app_env=env, security_profile=SecurityProfile.BASELINE)


def test_baseline_allowed_in_local() -> None:
    """SECURITY_PROFILE=baseline is toegestaan in APP_ENV=local voor vergelijking."""
    cfg = Settings(app_env=AppEnv.LOCAL, security_profile=SecurityProfile.BASELINE)
    assert cfg.security_profile == SecurityProfile.BASELINE
    assert cfg.app_env == AppEnv.LOCAL


def test_secret_redacting_filter_scrubs_secrets_and_document_content() -> None:
    """API-sleutels, wachtwoorden, cookies, CSRF-tokens en documentinhoud worden gemaskeerd."""
    record = logging.LogRecord(
        name="app.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=(
            "call with GEMINI_API_KEY=AIzaSyDummySecretKey1234567890 "
            "cookie: vdb_session=abc123secretvalue; password=SuperSecretPassword! "
            "Bearer eyJhbGciOiJIUzI1NiJ9.dummy"
        ),
        args=(),
        exc_info=None,
    )
    record.csrf_token = "csrf-secret-value-xyz"
    record.content = "Vertrouwelijk salarisrapport van partner."

    log_filter = SecretRedactingFilter()
    assert log_filter.filter(record) is True

    formatter = JsonLogFormatter()
    output = formatter.format(record)
    parsed = json.loads(output)

    assert "AIzaSyDummySecretKey1234567890" not in output
    assert "abc123secretvalue" not in output
    assert "SuperSecretPassword!" not in output
    assert "eyJhbGciOiJIUzI1NiJ9.dummy" not in output
    assert "csrf-secret-value-xyz" not in output
    assert "Vertrouwelijk salarisrapport" not in output

    assert parsed["csrf_token"] == REDACTED
    assert parsed["content"] == TRUNCATED_CONTENT
