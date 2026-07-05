# Multi-stage build: a heavier "builder" stage resolves and installs
# dependencies with uv; the final image only carries the built virtualenv
# and application code, keeping the shipped image small and free of build
# tooling (compilers, uv itself) that has no business being in production.

FROM python:3.12-slim AS builder

RUN pip install --no-cache-dir uv

WORKDIR /app

# Copy only dependency-defining files first so Docker's layer cache is
# reused whenever application code changes but dependencies don't.
COPY pyproject.toml ./
COPY backend/pyproject.toml backend/pyproject.toml

RUN uv venv /opt/venv
ENV VIRTUAL_ENV=/opt/venv
ENV PATH="/opt/venv/bin:$PATH"

RUN cd backend && uv pip install -e .

COPY backend/src backend/src

FROM python:3.12-slim AS runtime

RUN groupadd --system app && useradd --system --gid app app

COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /app/backend/src /app/backend/src

ENV VIRTUAL_ENV=/opt/venv
ENV PATH="/opt/venv/bin:$PATH"
ENV PYTHONPATH=/app/backend/src
ENV PYTHONUNBUFFERED=1

WORKDIR /app
USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import httpx; httpx.get('http://localhost:8000/api/v1/health').raise_for_status()"

CMD ["uvicorn", "opspilot.main:app", "--host", "0.0.0.0", "--port", "8000"]
