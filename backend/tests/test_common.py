"""Cross-module infrastructure tests."""

import logging

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from common.fields import fields
from common.http.exception_handlers import register_exception_handlers
from common.tasks import TaskManager
from kernel.application.exception import ApplicationException
from kernel.domain.uow import IUnitOfWork
from kernel.errors import GeneralErrors


class SampleModel(BaseModel):
    """Model used by the field-name helper."""

    title: str
    count: int


class RecordingUnitOfWork(IUnitOfWork):
    """Unit of work that records commit/rollback calls."""

    def __init__(self, *, fail_commit: bool = False) -> None:
        self.commits = 0
        self.rollbacks = 0
        self._fail_commit = fail_commit

    async def commit(self) -> None:
        """Commit or fail as configured."""
        if self._fail_commit:
            raise RuntimeError("commit failed")
        self.commits += 1

    async def rollback(self) -> None:
        """Record a rollback."""
        self.rollbacks += 1


def test_fields_returns_existing_names() -> None:
    """Field helper exposes model field names as attributes."""
    assert fields(SampleModel).title == "title"
    assert fields(SampleModel(title="x", count=1)).count == "count"


def test_fields_rejects_unknown_name() -> None:
    """Typos must fail instead of returning the raw attribute name."""
    with pytest.raises(AttributeError, match="missing"):
        _ = fields(SampleModel).missing  # pyright: ignore[reportAttributeAccessIssue]


@pytest.mark.asyncio
async def test_uow_commits_on_success() -> None:
    """Successful block is committed once."""
    uow = RecordingUnitOfWork()
    async with uow:
        pass
    assert uow.commits == 1
    assert uow.rollbacks == 0


@pytest.mark.asyncio
async def test_uow_rollbacks_on_error() -> None:
    """An exception inside the block triggers rollback, not commit."""
    uow = RecordingUnitOfWork()
    with pytest.raises(RuntimeError, match="boom"):
        async with uow:
            raise RuntimeError("boom")
    assert uow.commits == 0
    assert uow.rollbacks == 1


@pytest.mark.asyncio
async def test_uow_rollbacks_when_commit_fails() -> None:
    """A failed commit must not leave the transaction open."""
    uow = RecordingUnitOfWork(fail_commit=True)
    with pytest.raises(RuntimeError, match="commit failed"):
        async with uow:
            pass
    assert uow.rollbacks == 1


@pytest.mark.asyncio
async def test_task_manager_logs_failed_task(caplog: pytest.LogCaptureFixture) -> None:
    """A crashed background task is visible in logs."""

    async def boom() -> None:
        raise RuntimeError("background failed")

    manager = TaskManager()
    with caplog.at_level(logging.ERROR, logger="common.tasks"):
        task = manager.spawn(boom(), name="boom")
        with pytest.raises(RuntimeError, match="background failed"):
            await task

    assert manager.get("boom") is None
    assert "Background task boom failed" in caplog.text


def test_app_exception_uses_catalog_payload() -> None:
    """ApplicationException is rendered through the shared error envelope."""
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/missing")
    async def missing() -> None:
        raise ApplicationException(GeneralErrors.NOT_FOUND, cause="order 1")

    with TestClient(app) as test_client:
        response = test_client.get("/missing")

    assert response.status_code == 404
    assert response.json() == {
        "error_group": "general",
        "error_code": 1,
        "message": "Not found",
        "cause": "order 1",
    }


def test_validation_error_uses_catalog_payload() -> None:
    """Request validation uses the same error envelope as AppException."""
    app = FastAPI()
    register_exception_handlers(app)

    class Payload(BaseModel):
        name: str

    @app.post("/items")
    async def create(payload: Payload) -> Payload:
        return payload

    with TestClient(app) as test_client:
        response = test_client.post("/items", json={})

    body = response.json()
    assert response.status_code == 422
    assert body["error_group"] == "general"
    assert body["error_code"] == 3
    assert body["message"] == "Validation error"
    assert body["cause"]
