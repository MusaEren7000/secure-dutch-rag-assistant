"""FastAPI-applicatie voor de beveiligde RAG-assistent."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import (
    audit,
    auth,
    chat,
    chunks,
    documents,
    evaluations,
    feedback,
    health,
    retrieval,
    threads,
)
from app.config import get_settings
from app.security.logging import configure_logging

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Controleer beveiligingsprofiel en configureer logging bij opstarten."""
    settings = get_settings()
    configure_logging(settings.log_level)
    logger.info(
        "Backend gestart (APP_ENV=%s, SECURITY_PROFILE=%s, "
        "CHAT_PROVIDER=%s, EMBEDDING_PROVIDER=%s)",
        settings.app_env.value,
        settings.security_profile.value,
        settings.chat_provider.value,
        settings.embedding_provider.value,
    )
    yield


def create_app() -> FastAPI:
    """Bouw en configureer de FastAPI-instantie."""
    settings = get_settings()

    application = FastAPI(
        title="Van der Berg & De Vries Accountants B.V. — Beveiligde RAG-assistent (DEMO)",
        version="0.1.0",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token"],
    )

    @application.middleware("http")
    async def add_security_headers(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Onverwachte serverfout: %s", type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content={"detail": "Er is een interne fout opgetreden. Probeer het later opnieuw."},
        )

    application.include_router(health.router)
    application.include_router(auth.router)
    application.include_router(documents.router)
    application.include_router(retrieval.router)
    application.include_router(chunks.router)
    application.include_router(chat.router)
    application.include_router(evaluations.router)
    application.include_router(feedback.router)
    application.include_router(audit.router)
    application.include_router(threads.router)

    return application


app = create_app()
