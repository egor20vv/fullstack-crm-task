"""Process logging setup on top of stdlib logging.

Configure this before uvicorn starts, and pass ``log_config=None`` to
uvicorn so it does not replace handlers. Do not call ``basicConfig(force=True)``.
"""

import logging
import sys
from datetime import UTC, datetime
from typing import cast

import structlog
from structlog.dev import (
    Column,
    ColumnFormatter,
    ConsoleRenderer,
    KeyValueColumnFormatter,
)
from structlog.stdlib import ProcessorFormatter
from structlog.types import EventDict, Processor, WrappedLogger


_HANDLER_NAME = "kernel-structlog"


def _add_console_timestamp(
    _logger: WrappedLogger, _method: str, event_dict: EventDict
) -> EventDict:
    """UTC time as ``YYYY-MM-DD HH:MM:SS.mmm``, without ``T`` or ``Z``."""
    event_dict["timestamp"] = datetime.now(tz=UTC).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    return event_dict


class _UnpaddedLevel(ColumnFormatter):
    """Render ``[info]`` without padding to ``critical``."""

    def __init__(self, level_styles: dict[str, str], reset_style: str) -> None:
        self._level_styles = level_styles
        self._reset_style = reset_style

    def __call__(self, _key: str, value: object) -> str:
        level = str(value)
        style = self._level_styles.get(level, "")
        return f"[{style}{level}{self._reset_style}]"


def _console_renderer(*, colors: bool | None = None) -> ConsoleRenderer:
    """Console line: time, level, logger, request_id, event, then the rest."""
    use_colors = structlog.dev._has_colors if colors is None else colors
    styles = ConsoleRenderer.get_default_column_styles(use_colors)
    level_styles = {
        name: style + styles.bright
        for name, style in ConsoleRenderer.get_default_level_styles(use_colors).items()
    }
    kv = KeyValueColumnFormatter(
        styles.kv_key,
        styles.kv_value,
        styles.reset,
        value_repr=str,
    )
    logger_name = KeyValueColumnFormatter(
        key_style=None,
        value_style=styles.bright + styles.logger_name,
        reset_style=styles.reset,
        value_repr=str,
        prefix="[",
        postfix="]",
    )
    renderer = ConsoleRenderer(
        columns=[
            Column(
                "timestamp",
                KeyValueColumnFormatter(
                    key_style=None,
                    value_style=styles.timestamp,
                    reset_style=styles.reset,
                    value_repr=str,
                ),
            ),
            Column(
                "level",
                cast(ColumnFormatter, _UnpaddedLevel(level_styles, styles.reset)),
            ),
            Column("logger", logger_name),
            Column("logger_name", logger_name),
            Column(
                "request_id",
                KeyValueColumnFormatter(
                    key_style=styles.kv_key,
                    value_style=styles.kv_value,
                    reset_style=styles.reset,
                    value_repr=str,
                    prefix="[",
                    postfix="]",
                ),
            ),
            Column(
                "event",
                KeyValueColumnFormatter(
                    key_style=None,
                    value_style=styles.bright,
                    reset_style=styles.reset,
                    value_repr=str,
                ),
            ),
            Column("", kv),
        ],
    )
    renderer.sort_keys = False
    return renderer


def setup_logging(level: str = "INFO", *, json_output: bool = False) -> None:
    """Configure structlog and a single stdout handler.

    Existing handlers (pytest ``caplog``, a previous call) are kept, except
    our own handler which is replaced so reload does not stack duplicates.
    """
    shared: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        (
            structlog.processors.TimeStamper(fmt="iso", utc=True)
            if json_output
            else _add_console_timestamp
        ),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.UnicodeDecoder(),
        structlog.processors.format_exc_info,
    ]
    renderer: Processor = (
        structlog.processors.JSONRenderer() if json_output else _console_renderer()
    )

    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            *shared,
            ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    formatter = ProcessorFormatter(
        processors=[
            ProcessorFormatter.remove_processors_meta,
            renderer,
        ],
        foreign_pre_chain=shared,
    )
    handler = logging.StreamHandler(sys.stdout)
    handler.set_name(_HANDLER_NAME)
    handler.setFormatter(formatter)

    root = logging.getLogger()
    root.setLevel(level.upper())
    for existing in list(root.handlers):
        if existing.get_name() == _HANDLER_NAME:
            root.removeHandler(existing)
    root.addHandler(handler)
