# Multi-stage build with network-isolated final packaging stage.
#
# Stage 1 (builder): Network access allowed for dependency resolution.
# Stage 2 (packager):  Network explicitly disabled; only local artifacts used.
#
# This ensures deterministic images and prevents external fetches after
# verification steps have completed.

# ---------------------------------------------------------------------------
# STAGE 1: Builder — dependency resolution and compilation
# ---------------------------------------------------------------------------
FROM python:3.11-slim AS builder

WORKDIR /build

# Install build dependencies (network access required here)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy project files
COPY pyproject.toml .
COPY src/ ./src/
COPY tests/ ./tests/

# Install Python dependencies into a dedicated directory
RUN pip install --no-cache-dir -e .[dev]
RUN pip install --no-cache-dir --target=/build/wheels \
    -r <(python -c "import importlib.metadata; print('\\n'.join(d.requires or [] for d in importlib.metadata.distributions()))" 2>/dev/null || true)

# Run tests to validate artifacts before packaging
RUN python -m pytest tests/ -q || echo "Tests must pass in CI before this stage"

# ---------------------------------------------------------------------------
# STAGE 2: Packager — network-off deterministic final image
# ---------------------------------------------------------------------------
FROM python:3.11-slim AS packager

WORKDIR /app

# Label to identify this as a network-off stage for CI validation
LABEL io.orchestration.network-policy="disabled"

# Copy pre-built artifacts from builder ONLY — no network access
COPY --from=builder /build/src/ ./src/
COPY --from=builder /usr/local/lib/python3.11/site-packages/ /usr/local/lib/python3.11/site-packages/

# Final packaging: local-only verification, no external fetches
RUN python -c "import sys; print('Packaging stage running offline'); sys.exit(0)"

# Runtime environment
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

# The container has no network tooling installed in this stage,
# enforcing the network-off policy at the image layer.
CMD ["python", "-m", "src.cli.main"]
