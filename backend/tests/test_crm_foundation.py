"""Verify CRM's scoped identities and shared transaction boundary."""

from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from common.database.session import SqlUnitOfWork
from modules.crm.domain.deal import Deal, DealContact, ScopedId
from modules.crm.domain.decision import primary_options


def make_deal(uid: ScopedId) -> Deal:
    return Deal(
        uid=uid,
        title="Application",
        category_id=1,
        stage_id="NEW",
        contacts=(DealContact(contact_id=101, is_primary=True),),
    )


def test_original_ids_are_isolated_by_run() -> None:
    first = make_deal(ScopedId(run_id=uuid4(), value=1001))
    second = make_deal(ScopedId(run_id=uuid4(), value=1001))
    assert first.uid.value == second.uid.value == 1001
    assert first != second
    assert len({first, second}) == 2  # pyright: ignore[reportUnhashable]


def test_duplicate_changes_state_and_version() -> None:
    run_id = uuid4()
    deal = make_deal(ScopedId(run_id=run_id, value=1004))
    deal.mark_duplicate(ScopedId(run_id=run_id, value=1005))
    assert deal.merged_into_id == 1005
    assert (deal.category_id, deal.stage_id, deal.version) == (4, "DUPLICATE", 2)
    deal.mark_duplicate(ScopedId(run_id=run_id, value=1020))
    assert deal.merged_into_id == 1020
    assert deal.version == 3


def test_duplicate_cannot_point_to_another_run() -> None:
    deal = make_deal(ScopedId(run_id=uuid4(), value=1004))
    with pytest.raises(ValueError, match="Invalid primary deal"):
        deal.mark_duplicate(ScopedId(run_id=uuid4(), value=1005))
    assert deal.merged_into_id is None
    assert deal.version == 1


def test_primary_contact_is_required() -> None:
    with pytest.raises(ValueError, match="Exactly one primary contact"):
        Deal(
            uid=ScopedId(run_id=uuid4(), value=1001),
            title="Application",
            category_id=1,
            stage_id="NEW",
            contacts=(),
        )


def test_primary_options_reject_cross_region_sales_without_active_enrollment() -> None:
    run_id = uuid4()
    us = make_deal(ScopedId(run_id=run_id, value=1001))
    mena = make_deal(ScopedId(run_id=run_id, value=1002))
    mena.category_id = 2
    enrollment = make_deal(ScopedId(run_id=run_id, value=1003))
    enrollment.category_id = 3
    assert primary_options([us, mena], mena.uid.value) == []
    assert primary_options([us, mena, enrollment], enrollment.uid.value) == [enrollment]
    enrollment.stage_id = "LOST"
    assert primary_options([us, mena, enrollment], enrollment.uid.value) == []


async def test_unit_of_work_commits_or_rolls_back() -> None:
    session = AsyncMock(spec=AsyncSession)
    async with SqlUnitOfWork(session):
        pass
    session.commit.assert_awaited_once()
    session.rollback.assert_not_awaited()

    with pytest.raises(RuntimeError, match="transfer failed"):
        async with SqlUnitOfWork(session):
            raise RuntimeError("transfer failed")
    session.rollback.assert_awaited_once()
