FROM python:3.12-slim AS builder
RUN pip install --no-cache-dir uv
WORKDIR /app
COPY pyproject.toml ./
RUN uv venv /opt/venv
ENV VIRTUAL_ENV=/opt/venv
ENV PATH="/opt/venv/bin:$PATH"
RUN uv pip install -e .
COPY src src

FROM python:3.12-slim AS runtime
RUN groupadd --system app && useradd --system --gid app app
COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /app/src /app/src
ENV VIRTUAL_ENV=/opt/venv
ENV PATH="/opt/venv/bin:$PATH"
ENV PYTHONPATH=/app/src
ENV PYTHONUNBUFFERED=1
WORKDIR /app
USER app
EXPOSE 8004
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import httpx; httpx.get('http://localhost:8004/health').raise_for_status()"
CMD ["uvicorn", "recommendation_service.main:app", "--host", "0.0.0.0", "--port", "8004"]
