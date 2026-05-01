FROM python:3.11.5-slim-bullseye AS base

ENV PYTHONUNBUFFERED=1 \
	POETRY_VIRTUALENVS_CREATE=false \
	PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

FROM base AS builder
RUN apt-get update && apt-get install -y --no-install-recommends build-essential gcc && rm -rf /var/lib/apt/lists/*
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

FROM base AS runtime
# Create non-root user before copying files
RUN useradd --create-home --shell /bin/bash appuser
# Copy installed packages from builder stage
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin
# Copy application code
COPY . /app
RUN chown -R appuser:appuser /app
USER appuser

ENV PORT=8080
EXPOSE 8080

# Use exec form to ensure signals are forwarded correctly (SIGTERM for graceful shutdown)
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080", "--workers", "1"]
