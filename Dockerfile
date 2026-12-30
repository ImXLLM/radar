# Multi-stage production Dockerfile
FROM python:3.11-slim AS builder

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

# Runner stage
FROM python:3.11-slim AS runner

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create unprivileged user
RUN groupadd -g 1001 appgroup && \
    useradd -u 1001 -g appgroup -s /bin/bash -m appuser

# Copy installed python packages from builder
COPY --from=builder /root/.local /home/appuser/.local
ENV PATH=/home/appuser/.local/bin:$PATH

# Create persistent data volume directory
RUN mkdir -p /app/data && chown -R appuser:appgroup /app

# Copy application source
COPY --chown=appuser:appgroup . /app

USER appuser

EXPOSE 8000

ENV PORT=8000
ENV SQLITE_DB_PATH=/app/data/radar.db
ENV PYTHONUNBUFFERED=1

CMD ["python", "main.py"]
