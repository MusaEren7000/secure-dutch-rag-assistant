"""Getypte providerfouten met duidelijke Nederlandse foutmeldingen."""

from __future__ import annotations


class ProviderError(Exception):
    """Basisfout voor fouten vanuit een AI-provider."""

    def __init__(
        self,
        detail: str,
        *,
        status_code: int = 502,
        retryable: bool = False,
    ) -> None:
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code
        self.retryable = retryable


class ProviderConfigError(ProviderError):
    """Provider is niet juist geconfigureerd (bijv. ontbrekende API-sleutel)."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail, status_code=503, retryable=False)


class ProviderTimeoutError(ProviderError):
    """Time-out bij communicatie met de AI-provider."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail, status_code=504, retryable=True)


class ProviderRateLimitError(ProviderError):
    """Snelheidslimiet of dagquotum bereikt bij de AI-provider (HTTP 429)."""

    def __init__(
        self,
        detail: str,
        *,
        retry_after_seconds: float | None = None,
    ) -> None:
        super().__init__(detail, status_code=429, retryable=True)
        self.retry_after_seconds = retry_after_seconds


class ProviderUnavailableError(ProviderError):
    """AI-provider is tijdelijk niet bereikbaar of geeft een serverfout (5xx)."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail, status_code=503, retryable=True)


class ProviderResponseError(ProviderError):
    """Onverwacht of ongeldig antwoord ontvangen van de AI-provider."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail, status_code=502, retryable=False)
