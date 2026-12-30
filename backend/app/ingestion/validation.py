"""Strikte uploadvalidatie: extensie, grootte, magic bytes, macro's, XXE en ZIP-bommen."""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import PurePosixPath, PureWindowsPath

from fastapi import UploadFile
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.ingestion.exceptions import IngestionError

ALLOWED_EXTENSIONS: dict[str, str] = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".md": "md",
}

MAX_PDF_PAGES = 200
MAX_DOCX_ENTRIES = 250
MAX_DOCX_UNCOMPRESSED_BYTES = 30 * 1024 * 1024  # 30 MB
MAX_DOCX_COMPRESSION_RATIO = 50.0
MAX_FILENAME_LENGTH = 180

_STREAM_CHUNK_BYTES = 64 * 1024

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]+")
_PDF_ACTIVE_ACTION_RE = re.compile(rb"/(?:JS|JavaScript|Launch)(?![A-Za-z0-9])")
_XML_DANGEROUS_RE = re.compile(rb"(?i)<!(?:DOCTYPE|ENTITY)\b")

_BINARY_SIGNATURES: tuple[bytes, ...] = (
    b"%PDF-",
    b"PK\x03\x04",
    b"\x89PNG",
    b"MZ",
    b"\x7fELF",
    b"\xff\xd8\xff",
    b"GIF8",
)


def sanitize_filename(raw_name: str | None) -> tuple[str, str]:
    """Schoon de bestandsnaam op en valideer de toegestane extensie.

    Retourneert (veilige_bestandsnaam, file_type).
    """
    if not raw_name or not raw_name.strip():
        raise IngestionError("Geen geldige bestandsnaam opgegeven.", status_code=400)

    # Strip eventuele padcomponenten (Windows én POSIX) tegen path traversal.
    base = PureWindowsPath(raw_name).name
    base = PurePosixPath(base).name
    base = _CONTROL_CHARS_RE.sub("", base).strip()

    if not base or base in {".", ".."}:
        raise IngestionError("Ongeldige bestandsnaam.", status_code=400)

    suffix = PurePosixPath(base).suffix.lower()
    file_type = ALLOWED_EXTENSIONS.get(suffix)
    if file_type is None:
        raise IngestionError(
            "Alleen PDF-, DOCX- en Markdown-bestanden (.pdf, .docx, .md) zijn toegestaan.",
            status_code=400,
        )

    if len(base) > MAX_FILENAME_LENGTH:
        stem = PurePosixPath(base).stem[: MAX_FILENAME_LENGTH - len(suffix)]
        base = f"{stem}{suffix}"

    return base, file_type


async def read_upload_limited(upload: UploadFile, max_bytes: int) -> bytes:
    """Lees een geüpload bestand gefragmenteerd in en breek af boven max_bytes."""
    buffer = bytearray()
    while True:
        chunk = await upload.read(_STREAM_CHUNK_BYTES)
        if not chunk:
            break
        buffer.extend(chunk)
        if len(buffer) > max_bytes:
            max_mb = max_bytes // (1024 * 1024)
            raise IngestionError(
                f"Het bestand is te groot. De maximale bestandsgrootte is {max_mb} MB.",
                status_code=413,
            )

    if len(buffer) == 0:
        raise IngestionError("Het geüploade bestand is leeg.", status_code=400)

    return bytes(buffer)


def _validate_pdf(data: bytes) -> None:
    if not data.startswith(b"%PDF-"):
        raise IngestionError(
            "Het bestand heeft geen geldige PDF-handtekening.",
            status_code=400,
        )

    if _PDF_ACTIVE_ACTION_RE.search(data):
        raise IngestionError(
            "PDF-bestanden met actieve scripts of opdrachten (JavaScript/Launch) worden geweigerd.",
            status_code=400,
        )

    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
    except (PdfReadError, ValueError, OSError) as exc:
        raise IngestionError(
            "Het PDF-bestand kon niet veilig worden gelezen.",
            status_code=400,
        ) from exc

    if reader.is_encrypted:
        raise IngestionError(
            "Versleutelde PDF-bestanden worden niet ondersteund.",
            status_code=400,
        )

    if len(reader.pages) == 0:
        raise IngestionError("Het PDF-bestand bevat geen pagina's.", status_code=422)

    if len(reader.pages) > MAX_PDF_PAGES:
        raise IngestionError(
            f"Het PDF-bestand heeft te veel pagina's (maximaal {MAX_PDF_PAGES}).",
            status_code=400,
        )


def _validate_docx(data: bytes) -> None:
    if not data.startswith(b"PK\x03\x04"):
        raise IngestionError(
            "Het bestand heeft geen geldige DOCX-handtekening.",
            status_code=400,
        )

    try:
        with zipfile.ZipFile(io.BytesIO(data), mode="r") as archive:
            members = archive.infolist()
            if len(members) > MAX_DOCX_ENTRIES:
                raise IngestionError(
                    "Het DOCX-bestand bevat te veel interne onderdelen en is geweigerd.",
                    status_code=400,
                )

            names_lower = {info.filename.lower() for info in members}
            if "[content_types].xml" not in names_lower or "word/document.xml" not in names_lower:
                raise IngestionError(
                    "Het bestand is geen geldig Word-document (.docx).",
                    status_code=400,
                )

            for name in names_lower:
                if name.endswith("vbaproject.bin"):
                    raise IngestionError(
                        "DOCX-bestanden met macro's (vbaProject.bin) zijn niet toegestaan.",
                        status_code=400,
                    )

            total_uncompressed = 0
            for info in members:
                if info.file_size < 0:
                    raise IngestionError(
                        "Ongeldige archiefstructuur in DOCX-bestand.",
                        status_code=400,
                    )
                total_uncompressed += info.file_size
                if total_uncompressed > MAX_DOCX_UNCOMPRESSED_BYTES:
                    raise IngestionError(
                        "Het uitgepakte DOCX-bestand overschrijdt de veiligheidslimiet (30 MB).",
                        status_code=400,
                    )
                compressed = max(info.compress_size, 1)
                if (info.file_size / compressed) > MAX_DOCX_COMPRESSION_RATIO and (
                    info.file_size > 1024 * 1024
                ):
                    raise IngestionError(
                        "Verdachte compressieverhouding gedetecteerd in DOCX-bestand.",
                        status_code=400,
                    )

                lower_name = info.filename.lower()
                if lower_name.endswith((".xml", ".rels")):
                    xml_bytes = archive.read(info)
                    if _XML_DANGEROUS_RE.search(xml_bytes):
                        raise IngestionError(
                            "Onveilige XML-declaraties (DOCTYPE/ENTITY) gedetecteerd in DOCX.",
                            status_code=400,
                        )
    except zipfile.BadZipFile as exc:
        raise IngestionError(
            "Het DOCX-bestand is beschadigd of geen geldig ZIP/DOCX-archief.",
            status_code=400,
        ) from exc


def _validate_markdown(data: bytes) -> None:
    if any(data.startswith(sig) for sig in _BINARY_SIGNATURES):
        raise IngestionError(
            "Het Markdown-bestand lijkt binair te zijn en is geweigerd.",
            status_code=400,
        )

    if b"\x00" in data:
        raise IngestionError(
            "Het Markdown-bestand bevat ongeldige binaire bytes.",
            status_code=400,
        )

    try:
        data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise IngestionError(
            "Het Markdown-bestand moet geldige UTF-8-tekst zijn.",
            status_code=400,
        ) from exc


def validate_file_bytes(data: bytes, file_type: str, max_bytes: int) -> None:
    """Voer alle beveiligingscontroles uit op de bestandsinhoud."""
    if not data:
        raise IngestionError("Het bestand is leeg.", status_code=400)

    if len(data) > max_bytes:
        max_mb = max_bytes // (1024 * 1024)
        raise IngestionError(
            f"Het bestand is te groot. De maximale bestandsgrootte is {max_mb} MB.",
            status_code=413,
        )

    if file_type == "pdf":
        _validate_pdf(data)
    elif file_type == "docx":
        _validate_docx(data)
    elif file_type == "md":
        _validate_markdown(data)
    else:
        raise IngestionError("Niet-ondersteund bestandstype.", status_code=400)
