"""Pytest fixtures."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.factory import create_app
from app.settings import AppSettings


@pytest.fixture
def settings() -> AppSettings:
    """Process settings that do not depend on a local ``.env`` file."""
    return AppSettings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        app_name="app",
        environment="dev",
        debug=False,
        log_level="INFO",
        log_json=False,
        host="127.0.0.1",
        port=8000,
    )


@pytest.fixture
def client(settings: AppSettings) -> Iterator[TestClient]:
    """HTTP client with application lifespan."""
    with TestClient(create_app(settings)) as test_client:
        yield test_client
