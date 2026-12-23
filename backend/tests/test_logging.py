"""Console log line layout."""

import re

from kernel.core.logging import _add_console_timestamp, _console_renderer


def test_console_timestamp_is_space_separated_milliseconds() -> None:
    """No ISO ``T``/``Z``, three fractional digits."""
    event = _add_console_timestamp(None, "info", {})
    assert re.fullmatch(
        r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3}", event["timestamp"]
    )


def test_console_log_order() -> None:
    """Time, level, logger, request id, then the event and leftover fields."""
    line = _console_renderer(colors=False)(
        None,
        "info",
        {
            "timestamp": "2026-09-05 14:39:35.918",
            "level": "info",
            "logger": "modules.orders.application.orders",
            "request_id": "e1c8b350-6300-4f7e-8a7e-3646204d55fe",
            "event": "order_created",
            "order_id": "c2eac2cc-52c4-4853-b3ef-f94cf7f88317",
        },
    )
    assert line == (
        "2026-09-05 14:39:35.918 [info] [modules.orders.application.orders] "
        "[request_id=e1c8b350-6300-4f7e-8a7e-3646204d55fe] "
        "order_created order_id=c2eac2cc-52c4-4853-b3ef-f94cf7f88317"
    )


def test_console_log_omits_missing_request_id() -> None:
    """Startup lines have no request id column."""
    line = _console_renderer(colors=False)(
        None,
        "info",
        {
            "timestamp": "2026-09-05 14:39:35.918",
            "level": "info",
            "logger": "uvicorn.error",
            "event": "Application startup complete.",
        },
    )
    assert line == (
        "2026-09-05 14:39:35.918 [info] [uvicorn.error] Application startup complete."
    )
