"""Structured logging configuration with request trace identifiers."""

from contextvars import ContextVar
import logging
import sys
from typing import Optional

from app.core.config import get_settings

_trace_id_var: ContextVar[str] = ContextVar("trace_id", default="-")


def get_trace_id() -> str:
    """Return the active request/turn trace identifier."""
    return _trace_id_var.get()


def set_trace_id(trace_id: str):
    """Bind a trace identifier into the current execution context and return its reset token."""
    return _trace_id_var.set(trace_id)


def reset_trace_id(token) -> None:
    """Restore previous trace identifier context."""
    _trace_id_var.reset(token)


class TraceIdFilter(logging.Filter):
    """Inject current ContextVar trace_id into every emitted LogRecord."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.trace_id = get_trace_id()
        return True


def configure_logging(level: Optional[str] = None) -> None:
    """Configure root logger formatting, trace filter, and verbosity."""
    log_level_name = (level or get_settings().LOG_LEVEL).upper()
    numeric_level = getattr(logging, log_level_name, logging.INFO)

    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)
    trace_filter = TraceIdFilter()

    if not root_logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.addFilter(trace_filter)
        formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)-8s | %(trace_id)s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        root_logger.addHandler(handler)
    else:
        for handler in root_logger.handlers:
            handler.setLevel(numeric_level)
            if not any(isinstance(f, TraceIdFilter) for f in handler.filters):
                handler.addFilter(trace_filter)


def get_logger(name: str) -> logging.Logger:
    """Return a named logger after ensuring logging is configured."""
    if not logging.getLogger().handlers:
        configure_logging()
    return logging.getLogger(name)
