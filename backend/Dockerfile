FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl fonts-dejavu-core tesseract-ocr tesseract-ocr-nld \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Installeer eerst alleen package-metadata zodat Docker layer caching optimaal werkt
COPY pyproject.toml ./
COPY app/__init__.py ./app/__init__.py
RUN pip install --no-cache-dir -e ".[dev]"

COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
COPY tests ./tests

# Draai als niet-root gebruiker voor betere containerisolatie
RUN useradd --create-home --shell /usr/sbin/nologin appuser \
    && mkdir -p /app/data/demo_docs /app/data/uploads /app/eval/results \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

CMD ["sh", "-c", "python -m app.scripts.bootstrap && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
