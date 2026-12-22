
# syntax=docker/dockerfile:1.7

FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_ROOT_USER_ACTION=ignore

WORKDIR /app

# PDF and document-processing system libraries
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    libglib2.0-0 \
    libgl1 \
    tesseract-ocr \
    tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*

# Copy project configuration and application source
COPY pyproject.toml ./
COPY src ./src
COPY scripts ./scripts

# Install project and dependencies, with persistent pip download cache
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install \
    --retries 10 \
    --timeout 300 \
    .

# Create non-root application user
RUN useradd --create-home appuser \
    && mkdir -p /app/data \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

CMD ["uvicorn", "regulasense.main:app", "--host", "0.0.0.0", "--port", "8000"]