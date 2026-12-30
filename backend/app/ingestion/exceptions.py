"""Foutklassen voor veilige documentverwerking met Nederlandse foutmeldingen."""

from __future__ import annotations


class IngestionError(Exception):
    """Beheerde fout tijdens validatie, parsen of opslaan van een document."""

    def __init__(self, detail: str, *, status_code: int = 400) -> None:
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code
