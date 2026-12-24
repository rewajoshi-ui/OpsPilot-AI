"""Structured logging configuration.

Design decision: every log line is structured (key-value / JSON), never a
free-text f-string. This is what makes `agent_runs`-style observability
(Phase 1, Section 5.4) actually queryable later — "show me every log line
for incident X with level=error" only works if logs are structured from
day one, not retrofitted.

Locally, logs render as readable colored console output. In any
non-local environment, they render as JSON — the format CloudWatch Logs /
Loki both expect (Phase 1's portability story extends to logging too).
"""

import logging
import sys
from typing import cast

import structlog

from opspilot.core.config import Environment, Settings


def configure_logging(settings: Settings) -> None:
    """Configure structlog + stdlib logging once, at process startup."""

    shared_processors: list[structlog.typing.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    if settings.environment == Environment.LOCAL:
        renderer: structlog.typing.Processor = structlog.dev.ConsoleRenderer()
    else:
        renderer = structlog.processors.JSONRenderer()

    structlog.configure(
        processors=[*shared_processors, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    formatter = structlog.stdlib.ProcessorFormatter(
        processors=[structlog.stdlib.ProcessorFormatter.remove_processors_meta, renderer],
        foreign_pre_chain=shared_processors,
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.handlers = [handler]
    root_logger.setLevel(settings.log_level.upper())

    # Quiet down noisy third-party loggers unless we're explicitly debugging.
    for noisy in ("uvicorn.access", "httpx"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """Get a structlog logger bound to a module/component name.

    Usage: `log = get_logger(__name__)` then `log.info("incident_created", incident_id=...)`
    — event name first, structured fields as kwargs, never an f-string.
    """
    return cast(structlog.stdlib.BoundLogger, structlog.get_logger(name))
