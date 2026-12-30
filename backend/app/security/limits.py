"""Sliding-window rate limits en dagelijks gebruiks-/kostenlimiet in PostgreSQL."""

from __future__ import annotations

import hashlib
import math
import threading
import time
import uuid
from collections import defaultdict, deque
from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import RateLimitEvent, UsageLedger
from app.db.session import get_runtime_engine


class SlidingWindowRateLimiter:
    """Thread-safe in-memory rate limiter op basis van een schuivend tijdvenster."""

    def __init__(
        self,
        *,
        window_seconds: float = 60.0,
        now_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        self._window_seconds = window_seconds
        self._now_fn = now_fn
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check_and_consume(self, key: str, max_requests: int) -> tuple[bool, int]:
        """Controleer en registreer één verzoek.

        Retourneert (toegestaan, retry_after_seconden).
        """
        now = self._now_fn()
        cutoff = now - self._window_seconds

        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= max_requests:
                retry_after = max(1, math.ceil(self._window_seconds - (now - bucket[0])))
                return False, retry_after

            bucket.append(now)
            return True, 0

    def reset(self) -> None:
        """Wis alle actieve tellers (voor geautomatiseerde tests)."""
        with self._lock:
            self._buckets.clear()


class PostgresSlidingWindowRateLimiter:
    """Multi-replica veilige rate limiter op basis van PostgreSQL + advisory lock.

    Opent altijd een eigen korte transactie op de runtime-engine zodat een
    lopende `SET LOCAL` RLS-transactie van de aanroeper nooit wordt verstoord.
    """

    def __init__(self, *, window_seconds: float = 60.0) -> None:
        self._window_seconds = window_seconds

    def check_and_consume(self, key: str, max_requests: int) -> tuple[bool, int]:
        """Controleer en registreer één verzoek atomisch in PostgreSQL.

        Retourneert (toegestaan, retry_after_seconden).
        """
        bucket_key = key[:128]
        with Session(get_runtime_engine()) as rl_db:
            rl_db.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
                {"k": bucket_key},
            )
            now_ts = rl_db.execute(select(func.now())).scalar_one()
            cutoff = now_ts - timedelta(seconds=self._window_seconds)

            rl_db.execute(
                delete(RateLimitEvent).where(
                    RateLimitEvent.bucket_key == bucket_key,
                    RateLimitEvent.created_at <= cutoff,
                )
            )
            count_val, oldest_ts = rl_db.execute(
                select(
                    func.count(RateLimitEvent.id),
                    func.min(RateLimitEvent.created_at),
                ).where(RateLimitEvent.bucket_key == bucket_key)
            ).one()

            if int(count_val or 0) >= max_requests and oldest_ts is not None:
                elapsed = (now_ts - oldest_ts).total_seconds()
                retry_after = max(1, math.ceil(self._window_seconds - elapsed))
                rl_db.commit()
                return False, retry_after

            rl_db.add(
                RateLimitEvent(
                    id=uuid.uuid4(),
                    bucket_key=bucket_key,
                    created_at=now_ts,
                )
            )
            rl_db.commit()
            return True, 0

    def reset(self) -> None:
        """Wis alle actieve rate-limit tellers in PostgreSQL (voor tests)."""
        try:
            with Session(get_runtime_engine()) as rl_db:
                rl_db.execute(delete(RateLimitEvent))
                rl_db.commit()
        except SQLAlchemyError:
            # Bij unit tests zonder draaiende/gemigreerde DB veilig negeren.
            pass


_api_rate_limiter = PostgresSlidingWindowRateLimiter(window_seconds=60.0)
_login_rate_limiter = PostgresSlidingWindowRateLimiter(window_seconds=60.0)

LOGIN_MAX_ATTEMPTS_PER_MINUTE = 15


def reset_rate_limiters() -> None:
    """Reset alle rate limiters (voor tests)."""
    _api_rate_limiter.reset()
    _login_rate_limiter.reset()


def enforce_user_rate_limit(user_id: uuid.UUID, scope: str, max_per_minute: int) -> None:
    """Dwing het minuutlimiet af per ingelogde gebruiker en endpoint-categorie."""
    allowed, retry_after = _api_rate_limiter.check_and_consume(
        f"{scope}:{user_id}",
        max_per_minute,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                "U heeft te veel verzoeken achter elkaar verstuurd. "
                "Wacht enkele seconden en probeer het opnieuw."
            ),
            headers={"Retry-After": str(retry_after)},
        )


def enforce_login_rate_limit(client_ip: str | None) -> None:
    """Beperk het aantal inlogpogingen per IP-hash per minuut."""
    ip_token = hashlib.sha256((client_ip or "unknown").encode("utf-8")).hexdigest()[:16]
    allowed, retry_after = _login_rate_limiter.check_and_consume(
        f"login:{ip_token}",
        LOGIN_MAX_ATTEMPTS_PER_MINUTE,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Te veel inlogpogingen. Wacht een minuut en probeer het opnieuw.",
            headers={"Retry-After": str(retry_after)},
        )


def enforce_daily_usage_cap(db: Session, settings: Settings) -> None:
    """Controleer het dagelijkse vraag- en kostenlimiet in usage_ledger."""
    today = date.today()
    row = db.execute(
        select(
            func.count(UsageLedger.id).filter(UsageLedger.operation == "chat"),
            func.coalesce(func.sum(UsageLedger.estimated_cost_usd), Decimal("0")),
        ).where(UsageLedger.usage_date == today)
    ).one()

    chat_count = int(row[0] or 0)
    total_cost = Decimal(str(row[1] or "0"))

    if chat_count >= settings.daily_question_cap:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                "Het dagelijkse gebruikslimiet voor de AI-assistent is bereikt. "
                "Probeer het morgen opnieuw."
            ),
        )
    if settings.daily_budget_usd_cap > Decimal("0") and (
        total_cost >= settings.daily_budget_usd_cap
    ):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                "Het dagelijkse kostenlimiet voor de AI-assistent is bereikt. "
                "Probeer het morgen opnieuw."
            ),
        )


def record_chat_usage(
    db: Session,
    *,
    user_id: uuid.UUID,
    provider: str,
    model_name: str,
    input_tokens: int,
    output_tokens_total: int,
    billed_cost_usd: Decimal,
) -> None:
    """Registreer één chat-aanroep in usage_ledger (zonder vraag- of documenttekst)."""
    db.add(
        UsageLedger(
            usage_date=date.today(),
            user_id=user_id,
            provider=provider,
            model_name=model_name,
            operation="chat",
            input_tokens=max(0, input_tokens),
            output_tokens=max(0, output_tokens_total),
            estimated_cost_usd=billed_cost_usd,
        )
    )
    db.commit()
