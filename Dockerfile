# ==================================
# Team Brain - Enterprise RAG Platform
# Production-Ready Dockerfile
# ==================================

# Stage 1: Build stage
FROM python:3.10-slim AS builder

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

# ================================
# CRITICAL: Install C/C++ build tools for tree-sitter
# tree-sitter requires gcc, g++, make to compile grammar libraries
# ================================
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    gcc \
    g++ \
    make \
    git \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for layer caching
COPY requirements.txt .

# Install Python dependencies
# Tree-sitter grammars will be compiled during this step
RUN pip install --user -r requirements.txt

# ==================================
# Stage 2: Production stage
# ==================================
FROM python:3.10-slim AS production

# Labels
LABEL maintainer="Team Brain <team-brain@example.com>" \
    version="0.1.0" \
    description="Team Brain Enterprise RAG Platform API"

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    PATH="/home/appuser/.local/bin:$PATH"

# Create non-root user for security
RUN groupadd --gid 1000 appuser \
    && useradd --uid 1000 --gid 1000 --create-home appuser

WORKDIR /app

# Copy installed packages from builder stage
COPY --from=builder /root/.local /home/appuser/.local

# ================================
# Install runtime dependencies
# ================================
# Phase 2: Git for runtime cloning
# Phase 3.7.1: System libraries for Document Intelligence (Docling)
# CRITICAL: Install BEFORE switching to USER appuser (requires root)
RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    curl \
    libgl1 \
    libglib2.0-0 \
    tesseract-ocr \
    poppler-utils \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /tmp/repos \
    && chown appuser:appuser /tmp/repos

# Copy application code
COPY --chown=appuser:appuser ./app ./app

# Switch to non-root user
USER appuser

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

# Run the application
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
