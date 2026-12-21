FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install system dependencies
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# Copy packaging configuration
COPY pyproject.toml .

# IMPORTANT: Copy source BEFORE pip install
COPY src ./src

# Copy application scripts
COPY scripts ./scripts

# Install the application and dependencies
RUN python -m pip install --upgrade pip \
    && python -m pip install .

# Create non-root application user
RUN useradd --create-home appuser \
    && mkdir -p /usr/local/lib/python3.11/site-packages/rapidocr/models \
    && chown -R appuser:appuser /app \
    && chown -R appuser:appuser /usr/local/lib/python3.11/site-packages/rapidocr

USER appuser

EXPOSE 8000

# Start FastAPI
CMD ["uvicorn", "regulasense.main:app", "--host", "0.0.0.0", "--port", "8000"]