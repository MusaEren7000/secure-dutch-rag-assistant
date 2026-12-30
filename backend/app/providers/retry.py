"""Deterministische retry-helper met exponentiële backoff voor AI-providers."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable

from app.providers.errors import ProviderError, ProviderRateLimitError

logger = logging.getLogger(__name__)

MAX_BACKOFF_SECONDS = 10.0


def run_with_retries[T](
    operation_name: str,
    fn: Callable[[], T],
    *,
    max_retries: int,
    initial_backoff_seconds: float,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> T:
    """Voer een provideraanroep uit met gecontroleerde herhaalpogingen."""
    attempt = 0
    while True:
        try:
            return fn()
        except ProviderError as exc:
            if not exc.retryable or attempt >= max_retries:
                raise

            if isinstance(exc, ProviderRateLimitError) and exc.retry_after_seconds is not None:
                delay = min(max(exc.retry_after_seconds, 0.0), MAX_BACKOFF_SECONDS)
            else:
                delay = min(initial_backoff_seconds * (2**attempt), MAX_BACKOFF_SECONDS)

            logger.warning(
                "Provideraanroep mislukt (%s), poging %d/%d; opnieuw over %.2fs (status=%d)",
                operation_name,
                attempt + 1,
                max_retries + 1,
                delay,
                exc.status_code,
            )
            sleep_fn(delay)
            attempt += 1
