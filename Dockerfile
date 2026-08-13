# ============================================================
# PII Redaction Tool — Docker image for Hugging Face Spaces
# ============================================================
# Multi-stage build:
#   Stage 1: Build Next.js frontend (Node.js)
#   Stage 2: Run FastAPI backend (Python) serving static files + API
# ============================================================

# --- Stage 1: Build Frontend ---
FROM node:20-slim AS frontend-build

WORKDIR /build
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ .
RUN npm run build


# --- Stage 2: Python Runtime ---
FROM python:3.11-slim

# System deps for spaCy
RUN apt-get update && \
    apt-get install -y --no-install-recommends gcc g++ && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python deps
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && \
    python -m spacy download en_core_web_lg

# Copy application code
COPY *.py ./
COPY config.py pii_detector.py anonymizer.py document_handler.py \
     definitions_parser.py main.py api.py ./

# Copy built frontend
COPY --from=frontend-build /build/out ./frontend/out

# HF Spaces expects port 7860
EXPOSE 7860

# Run FastAPI via uvicorn
CMD ["python", "-m", "uvicorn", "api:app", "--host", "0.0.0.0", "--port", "7860"]
