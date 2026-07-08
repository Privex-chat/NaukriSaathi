# ─── Stage 1: dependency builder ─────────────────────────────
# Install Python packages into a separate layer so the final image
# doesn't need build tooling (gcc, etc.).
FROM python:3.11-slim AS builder

WORKDIR /build

# System deps needed to compile some Python packages
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt


# ─── Stage 2: runtime image ──────────────────────────────────
FROM python:3.11-slim

# ffmpeg: required by groq_client.py to convert WhatsApp OGG voice
# notes → WAV before sending to Whisper.  Without it voice notes
# silently produce empty transcriptions.
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Copy installed packages from builder stage
COPY --from=builder /install /usr/local

WORKDIR /app

# Create directories the app expects at runtime
RUN mkdir -p model_cache data

# Copy application source
COPY . .

# Non-root user for security
RUN addgroup --system appgroup && adduser --system --ingroup appgroup appuser \
    && chown -R appuser:appgroup /app
USER appuser

EXPOSE 8000

# APP_ENV is overridden by docker-compose env_file / environment block.
# Default to production so a bare `docker run` doesn't expose /docs.
ENV APP_ENV=production

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
