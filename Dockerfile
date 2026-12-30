# KAIROS-SOLO v1.0.0-RC1 Production Dockerfile for Railway PaaS
FROM python:3.11-slim

WORKDIR /app

# Install system dependencies & sqlite3
RUN apt-get update && apt-get install -y --no-install-recommends \
    sqlite3 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create unprivileged runner
RUN groupadd -g 1001 appgroup && \
    useradd -u 1001 -g appgroup -s /bin/bash -m appuser

# Install python requirements with no cache
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Create persistent mount point for Railway Volume
RUN mkdir -p /app/data && chown -R appuser:appgroup /app

# Copy application source
COPY --chown=appuser:appgroup . /app

USER appuser

ENV PORT=8000
ENV PYTHONUNBUFFERED=1
ENV KAIROS_VAULT_DB=/app/data/kairos_vault.db

CMD ["python", "scripts/run_solo_cockpit.py"]
