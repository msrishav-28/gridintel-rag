# Multi-stage Dockerfile for POWERGRID RAG
# Build the static frontend
FROM node:22-alpine as frontend

WORKDIR /app/frontend

# Copy frontend package files
COPY frontend/package*.json ./
COPY frontend/tsconfig*.json ./
COPY frontend/vite.config.ts ./
COPY frontend/tailwind.config.js ./
COPY frontend/postcss.config.js ./

# Install dependencies
RUN npm ci

# Copy frontend source
COPY frontend/ .

# Build frontend
RUN npm run build

# Install runtime dependencies directly into the final image
FROM python:3.12-slim-bookworm as production

WORKDIR /app

# Install system dependencies for production
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr libreoffice-writer libgl1 libatomic1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app/backend
COPY backend/requirements.txt .
ENV PIP_DEFAULT_TIMEOUT=180
RUN pip install --no-cache-dir torch==2.15.0 torchvision==0.29.1 --index-url https://download.pytorch.org/whl/cpu && pip install --no-cache-dir -r requirements.txt
COPY backend/ .

ENV PLAYWRIGHT_BROWSERS_PATH=/opt/playwright
RUN python -m playwright install --with-deps chromium --only-shell && chmod -R a+rX /opt/playwright

# Copy frontend build from stage 2
COPY --from=frontend /app/frontend/dist /app/static

# Create data directory
RUN useradd --create-home smartops && mkdir -p /app/data && chown -R smartops:smartops /app/data
WORKDIR /app/backend
USER smartops

# Set environment variables
ENV PYTHONUNBUFFERED=1
ENV PORT=8000
ENV STATIC_DIR=/app/static
ENV LANCEDB_CONFIG_DIR=/app/data/lancedb_config
ENV HF_HOME=/app/data/huggingface
ENV LANCEDB_PATH=/app/data/lancedb
ENV TESSDATA_PREFIX=/usr/share/tesseract-ocr/5/tessdata

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://localhost:'+os.getenv('PORT','8000')+'/ping', timeout=3)" || exit 1

# Start command
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port \"${PORT:-8000}\""]
