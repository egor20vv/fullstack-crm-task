"""Optional real PostgreSQL integration checks (CRM_TEST_DATABASE_URL)."""

import asyncio
import os
from copy import deepcopy
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.factory import create_app
from app.settings import AppSettings
from common.database.session import SqlUnitOfWork
from kernel.domain import DateTime
from modules.crm.application.input import InitialState
from modules.crm.application.service import CrmService
from modules.crm.domain.deal import Deal, DealContact, ScopedId
from modules.crm.domain.decision import Outcome
from modules.crm.infrastructure.store import SqlCrmStore
from modules.runs.domain.run import Run, RunStatus
from modules.runs.infrastructure.repository import SqlRunRepository
from test_scenarios import EXPECTED, MOCK


URL = os.environ.get("CRM_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not URL,
    reason="Run Alembic against a dedicated PostgreSQL and set CRM_TEST_DATABASE_URL",
)


def test_postgres_api_all_mock_and_manual_resolution():
    assert URL is not None
    settings = AppSettings(database_url=URL, _env_file=None)  # pyright: ignore[reportCallIssue]
    with TestClient(create_app(settings)) as client:
        reference = client.get("/crm/reference-data")
        assert reference.status_code == 200
        assert "IN_PROGRESS" in reference.json()["stages"]
        assert "USD" in reference.json()["currencies"]
        assert (
            client.post("/runs", json={"body": {"request_id": "invalid"}}).status_code
            == 422
        )
        bodies = [entry["body"] for entry in MOCK["requests"]]
        assert client.post("/runs", json={}).status_code == 422
        response = client.post("/runs", json={"bodies": bodies})
        assert response.status_code == 200, response.text
        run = response.json()
        assert run["status"] == "COMPLETED", run
        assert run["summary"] == {
            "CREATED": 6,
            "AUTO_MERGED": 7,
            "REVIEW_REQUIRED": 4,
            "REPLAYED": 1,
            "ERROR": 0,
        }
        run_id = run["uid"]
        deliveries = client.get(f"/runs/{run_id}/items").json()
        assert [item["outcome"] for item in deliveries] == EXPECTED, deliveries
        assert [item["body"] for item in deliveries] == bodies
        first_page = client.get(f"/runs/{run_id}/items", params={"limit": 3}).json()
        next_page = client.get(
            f"/runs/{run_id}/items",
            params={"limit": 3, "after_ordinal": first_page[-1]["ordinal"]},
        ).json()
        assert first_page + next_page == deliveries[:6]
        root = client.get(f"/runs/{run_id}/deals/1004").json()
        assert root["merged_into_id"] == 1005
        result = deliveries[15]["result"]
        review_id = result["review_id"]
        path = f"/runs/{run_id}/reviews/{review_id}"
        comparison = client.get(
            f"{path}/comparison",
            params=[
                ("participant_ids", 1001),
                ("participant_ids", result["incoming_id"]),
            ],
        ).json()
        assert comparison["incoming_id"] == result["incoming_id"]
        assert comparison["allowed_primary_ids"] == [1001]
        assert set(comparison["conflicts"]["custom_fields.grade"]) == {"G5", "G6", None}
        resolution = client.post(
            f"{path}/resolve",
            json={
                "operation_id": "verify-16",
                "action": "merge",
                "expected_versions": comparison["versions"],
                "primary_deal_id": 1001,
                "participant_ids": [1001, result["incoming_id"]],
                "choices": {
                    "custom_fields.grade": "G6",
                    "financial": {"opportunity": "2000", "currency_id": "USD"},
                },
            },
        )
        assert resolution.status_code == 200, resolution.text
        reopened = client.get(f"{path}/comparison").json()
        assert reopened["status"] == "RESOLVED"
        assert reopened["resolution"]["action"] == "merge"
        assert reopened["resolution"]["primary_id"] == 1001
        combined = client.get(f"/runs/{run_id}/deals/1001").json()
        assert combined["custom_fields"]["grade"] == "G6"
        assert {file["file_id"] for file in combined["files"]} == {
            501,
            502,
            503,
            504,
            505,
            506,
            507,
        }
        separate = client.post("/runs", json={"body": bodies[15]}).json()
        assert separate["status"] == "COMPLETED"
        latest = client.get("/runs", params={"limit": 1}).json()
        earlier = client.get(
            "/runs", params={"limit": 1, "before": latest[0]["uid"]}
        ).json()
        assert latest[0]["uid"] == separate["uid"]
        assert earlier[0]["uid"] == run_id
        assert (
            client.get(f"/runs/{separate['uid']}/deals/1001").json()["custom_fields"][
                "grade"
            ]
            == "G5"
        )
        assert (
            client.get(f"/runs/{run_id}/items").json()[15]["outcome"]
            == "REVIEW_REQUIRED"
        )
        manual_body = deepcopy(MOCK["requests"][16]["body"])
        manual_response = client.post("/runs", json={"body": manual_body})
        assert manual_response.status_code == 200, manual_response.text
        manual_id = manual_response.json()["uid"]
        manual_delivery = client.get(f"/runs/{manual_id}/items").json()[0]
        assert manual_delivery["body"] == manual_body
        assert manual_delivery["outcome"] == "CREATED"
        details = client.get(f"/runs/{run_id}/deals/1001/details").json()
        assert details["files"]["501"]["id"] == 501
        assert details["files"]["502"]["id"] == 502
        assert "communications" in details["contacts"]["101"]
        historical = client.get(
            f"/runs/{run_id}/deals/{deliveries[4]['result']['incoming_id']}/details"
        ).json()
        assert "1003" in historical["historical"]
        queued = client.post("/runs?wait=false", json={"bodies": [bodies[0]]}).json()
        assert queued["status"] == "QUEUED"
        progress = queued
        import time

        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            progress = client.get(f"/runs/{queued['uid']}").json()
            if progress["status"] in ("COMPLETED", "FAILED"):
                break
            time.sleep(0.05)
        assert progress["status"] == "COMPLETED"
        assert progress["processed_requests"] == 1
        for index, body in enumerate(bodies):
            batch = [bodies[0], body] if index == 17 else [body]
            separate = client.post("/runs", json={"bodies": batch}).json()
            assert separate["status"] == "COMPLETED"
            items = client.get(f"/runs/{separate['uid']}/items").json()
            assert [item["body"] for item in items] == batch
            assert items[-1]["outcome"] == EXPECTED[index]


async def test_postgres_concurrent_deliveries():
    assert URL is not None
    engine = create_async_engine(URL, isolation_level="SERIALIZABLE")
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    run = Run(status=RunStatus.RUNNING, total_requests=2, started_at=DateTime.now())
    try:
        async with sessions() as session:
            async with SqlUnitOfWork(session):
                await SqlRunRepository(session).save(run)
            await CrmService(
                SqlCrmStore(session, run.uid.value), SqlUnitOfWork(session)
            ).seed(InitialState.model_validate(MOCK["initial_state"]))
        body: dict[str, Any] = {
            "title": "New family",
            "category_id": 1,
            "stage_id": "NEW",
            "contacts": [
                {
                    "contact": {
                        "first_name": "Test",
                        "phones": [{"value_type": "MOBILE", "value": "+12025559999"}],
                    },
                    "is_primary": True,
                }
            ],
            "custom_fields": {"student_name": "New Student"},
        }

        async def process(request_id: str):
            async with sessions() as session:
                service = CrmService(
                    SqlCrmStore(session, run.uid.value), SqlUnitOfWork(session)
                )
                return await service.process({**body, "request_id": request_id})

        first, second = await asyncio.gather(
            process("concurrent-1"), process("concurrent-2")
        )
        assert {first.outcome, second.outcome} == {
            Outcome.CREATED,
            Outcome.AUTO_MERGED,
        }, (first, second)
        replay_a, replay_b = await asyncio.gather(
            process("concurrent-replay"), process("concurrent-replay")
        )
        assert {replay_a.outcome, replay_b.outcome} == {
            Outcome.AUTO_MERGED,
            Outcome.REPLAYED,
        }, (replay_a, replay_b)
    finally:
        await engine.dispose()


async def test_postgres_rollback_after_file_write():
    assert URL is not None
    engine = create_async_engine(URL, isolation_level="SERIALIZABLE")
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    run = Run(status=RunStatus.RUNNING, total_requests=1, started_at=DateTime.now())

    class FailingStore(SqlCrmStore):
        async def save_deal(self, deal):
            await super().save_deal(deal)
            if deal.merged_into_id is not None:
                raise RuntimeError("Injected file transfer failure")

    try:
        async with sessions() as session:
            uow = SqlUnitOfWork(session)
            async with uow:
                await SqlRunRepository(session).save(run)
            store = SqlCrmStore(session, run.uid.value)
            await CrmService(store, uow).seed(
                InitialState.model_validate(MOCK["initial_state"])
            )
            primary = await store.get_deal(1001)
            assert primary is not None
            snapshot = primary.model_dump(mode="json")
            failure = await CrmService(
                FailingStore(session, run.uid.value), uow
            ).process(
                {
                    "request_id": "transfer-failure",
                    "title": "Request",
                    "category_id": 1,
                    "stage_id": "NEW",
                    "contacts": [{"contact": {"id": 101}, "is_primary": True}],
                    "custom_fields": {
                        "student_name": "John Smith",
                        "payment_proof": 507,
                    },
                }
            )
            assert failure.outcome == Outcome.ERROR
            unchanged = await store.get_deal(1001)
            assert (
                unchanged is not None and unchanged.model_dump(mode="json") == snapshot
            )
            assert await store.get_deal(1016) is None
    finally:
        await engine.dispose()


async def test_postgres_sequential_redirect_and_stale_review():
    from modules.crm.application.service import StaleComparison
    from test_scenarios import request

    assert URL is not None
    engine = create_async_engine(URL, isolation_level="SERIALIZABLE")
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    run = Run(status=RunStatus.RUNNING, total_requests=5, started_at=DateTime.now())
    try:
        async with sessions() as session:
            uow = SqlUnitOfWork(session)
            async with uow:
                await SqlRunRepository(session).save(run)
            store = SqlCrmStore(session, run.uid.value)
            service = CrmService(store, uow)
            await service.seed(InitialState.model_validate(MOCK["initial_state"]))
            previous = await service.process(
                request("previous", "G5", payment_enrollment_id="PREVIOUS")
            )
            pending = await service.process(request("pending", "G6"))
            assert previous.incoming_id is not None and pending.review_id is not None
            snapshot = await service.comparison(pending.review_id)
        async with sessions() as session:
            store = SqlCrmStore(session, run.uid.value)
            service = CrmService(store, SqlUnitOfWork(session))
            enrollment = await service.process(request("enrollment", "G5", category=3))
            assert (
                enrollment.outcome == Outcome.AUTO_MERGED
                and enrollment.primary_id is not None
            )
            root = enrollment.primary_id
            for deal_id in (1001, previous.incoming_id):
                deal = await store.get_deal(deal_id)
                assert deal is not None and deal.merged_into_id == root
            with pytest.raises(StaleComparison):
                await service.resolve(
                    pending.review_id,
                    "stale",
                    "merge",
                    snapshot["versions"],
                    1001,
                    {"custom_fields.grade": "G6"},
                )
            current = await service.comparison(pending.review_id)
            await service.resolve(
                pending.review_id,
                "fresh",
                "merge",
                current["versions"],
                root,
                {"custom_fields.grade": "G6"},
            )
            assert (
                await service.process(request("new-values", "G6"))
            ).outcome == Outcome.AUTO_MERGED
            assert (
                await service.process(request("old-values", "G5"))
            ).outcome == Outcome.REVIEW_REQUIRED
            earlier = await store.get_request("previous")
            assert earlier is not None and earlier.result.primary_id == 1001
    finally:
        await engine.dispose()


async def test_candidate_search_batches_large_shared_family():
    assert URL is not None
    engine = create_async_engine(URL, isolation_level="SERIALIZABLE")
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    run = Run(status=RunStatus.RUNNING, total_requests=1, started_at=DateTime.now())
    try:
        initial = deepcopy(MOCK["initial_state"])
        for index in range(30):
            initial["deals"].append(
                {
                    "id": 2000 + index,
                    "title": "Test deal",
                    "category_id": 1,
                    "stage_id": "NEW",
                    "contacts": [{"contact": {"id": 101}, "is_primary": True}],
                    "custom_fields": {"student_name": f"Child{index} Smith"},
                }
            )
        async with sessions() as session:
            uow = SqlUnitOfWork(session)
            async with uow:
                await SqlRunRepository(session).save(run)
            store = SqlCrmStore(session, run.uid.value)
            await CrmService(store, uow).seed(InitialState.model_validate(initial))
            incoming = Deal(
                uid=ScopedId(run_id=run.uid.value, value=9000),
                title="Incoming",
                category_id=1,
                stage_id="NEW",
                contacts=(DealContact(contact_id=101, is_primary=True),),
                custom_fields={"student_name": "John Smith"},
            )
            statements = []

            def count_statement(
                _conn, _cursor, statement, _parameters, _context, _executemany
            ):
                statements.append(statement)

            event.listen(engine.sync_engine, "before_cursor_execute", count_statement)
            try:
                candidates = await store.candidates(incoming)
            finally:
                event.remove(
                    engine.sync_engine, "before_cursor_execute", count_statement
                )
            assert {candidate.deal.uid.value for candidate in candidates} == {
                1001,
                *range(2000, 2030),
            }
            assert len(statements) <= 10, (
                "Candidate lookup should batch all relationships"
            )
            await store.relate(1001, 2000, "distinct")
            assert await store.any_distinct([1001, 2000, 2001])
            assert not await store.any_distinct([1001, 2001])
    finally:
        await engine.dispose()
