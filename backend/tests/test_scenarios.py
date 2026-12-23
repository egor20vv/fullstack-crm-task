"""Official fixtures and sequential merge, review, and replay checks."""

import json
from collections import Counter
from copy import deepcopy
from pathlib import Path

import pytest

from memory_crm import MemoryStore
from modules.crm.application.input import InitialState
from modules.crm.application.service import CrmService, StaleComparison
from modules.crm.domain.decision import Outcome
from modules.crm.domain.names import NameMatch, compare_names, student_name


MOCK = json.loads(
    (Path(__file__).parents[2] / "docs" / "raw_task" / "mock.json").read_text(
        encoding="utf-8"
    )
)
EXPECTED = [
    "CREATED",
    "CREATED",
    "AUTO_MERGED",
    "AUTO_MERGED",
    "CREATED",
    "AUTO_MERGED",
    "CREATED",
    "REVIEW_REQUIRED",
    "CREATED",
    "AUTO_MERGED",
    "AUTO_MERGED",
    "AUTO_MERGED",
    "REVIEW_REQUIRED",
    "AUTO_MERGED",
    "REVIEW_REQUIRED",
    "REVIEW_REQUIRED",
    "CREATED",
    "REPLAYED",
]


async def seeded():
    store = MemoryStore()
    service = CrmService(store, store)
    await service.seed(InitialState.model_validate(MOCK["initial_state"]))
    return service, store


async def test_all_mock_requests_in_order():
    service, store = await seeded()
    results = []
    for index, scenario in enumerate(MOCK["requests"]):
        result = await service.process(scenario["body"])
        assert result.outcome == EXPECTED[index], (scenario["scenario"], result)
        results.append(result)
    assert Counter(result.outcome for result in results) == Counter(EXPECTED)
    expected_primary = {
        2: 1001,
        3: 1002,
        5: 1005,
        9: 1010,
        10: 1011,
        11: 1012,
        13: 1014,
    }
    for index, primary in expected_primary.items():
        assert results[index].primary_id == primary
        assert store.deals[results[index].incoming_id].merged_into_id == primary
    assert store.deals[1004].merged_into_id == 1005
    assert store.deals[1015].merged_into_id == 1014
    assert store.deals[1003].stage_id == "LOST"
    assert store.deals[1008].closed is False
    assert store.deals[1001].assigned_by_id == 15
    assert store.deals[1001].custom_fields["grade"] == "G5"
    assert {file.file_id for file in store.deals[1001].files} == {501, 503, 504, 506}
    assert {ref.contact_id for ref in store.deals[1001].contacts}.isdisjoint({114})
    ethan = store.deals[results[16].incoming_id]
    assert ethan.opportunity == 0 and ethan.closed is False and ethan.comments == ""
    assert results[-1].incoming_id == results[0].incoming_id
    assert len(store.requests) == 17
    assert len(store.deals) == len(MOCK["initial_state"]["deals"]) + 17
    assert results[15].review_id is not None
    comparison = await service.comparison(results[15].review_id)
    assert results[1].candidate_roles[1001] == "DIFFERENT_STUDENT"
    assert results[4].candidate_roles[1003] == "HISTORICAL"
    assert results[5].candidate_roles[1004] == "INCLUDED"
    assert results[6].candidate_roles[1006] == "INDEPENDENT_PIPELINE"
    assert (
        results[10].before[results[10].incoming_id]["student_identity"]["value"]
        == "Ray Sam"
    )
    assert (
        results[10].before[results[10].incoming_id]["student_identity"]["source"]
        == "title"
    )
    assert (
        results[11].before[results[11].incoming_id]["student_identity"]["source"]
        == "comments"
    )
    assert results[15].candidate_roles[results[1].incoming_id] == "DIFFERENT_STUDENT"
    assert comparison["files"][501]["name"] == "contract.pdf"
    assert comparison["files"][502]["name"] == "contract.pdf"
    assert comparison["contacts"][102]["communications"]
    await service.resolve(
        results[15].review_id,
        "res-16",
        "merge",
        comparison["versions"],
        1001,
        {
            "custom_fields.grade": "G6",
            "financial": {"opportunity": 2000, "currency_id": "USD"},
        },
        [1001, results[15].incoming_id],
    )
    merged = store.deals[1001]
    assert merged.custom_fields["grade"] == "G6"
    assert merged.opportunity == 2000
    assert {ref.file_id for ref in merged.files} == {501, 502, 503, 504, 505, 506, 507}
    assert {ref.contact_id for ref in merged.contacts} >= {101, 102, 114}
    assert next(ref for ref in merged.contacts if ref.is_primary).contact_id == 101
    assert store.requests["req-16"].result.outcome == Outcome.REVIEW_REQUIRED


def request(
    request_id, grade=None, category=1, name: str | None = "John Smith", **fields
):
    custom = {"student_name": name, **fields}
    if grade is not None:
        custom["grade"] = grade
    return {
        "request_id": request_id,
        "title": "Application",
        "category_id": category,
        "stage_id": "NEW",
        "contacts": [{"contact": {"id": 101}, "is_primary": True}],
        "custom_fields": custom,
    }


async def test_sequential_merge_redirects_all_children_and_preserves_audit():
    service, store = await seeded()
    first = await service.process(request("first", "G5", payment_enrollment_id="P1"))
    second = await service.process(request("second", "G5", payment_enrollment_id="P2"))
    assert first.outcome == second.outcome == Outcome.AUTO_MERGED
    enrollment = await service.process(request("enrollment", "G5", category=3))
    assert enrollment.outcome == Outcome.AUTO_MERGED
    primary = enrollment.incoming_id
    assert primary is not None
    assert enrollment.primary_id == primary
    for deal_id in (1001, first.incoming_id, second.incoming_id):
        assert deal_id is not None
        assert store.deals[deal_id].merged_into_id == primary
    assert store.deals[primary].merged_into_id is None
    assert {ref.external_id for ref in store.deals[primary].payments} == {"P1", "P2"}
    assert store.requests["first"].result.primary_id == 1001
    mena = await service.process(request("mena", "G5", category=2))
    assert mena.outcome == Outcome.AUTO_MERGED and mena.primary_id == primary


async def test_safe_merge_during_review_and_resolved_history():
    service, store = await seeded()
    pending = await service.process(request("pending", "G6"))
    assert pending.outcome == Outcome.REVIEW_REQUIRED
    assert pending.review_id is not None
    comparison = await service.comparison(pending.review_id)
    safe = await service.process(request("safe", "G5"))
    assert safe.outcome == Outcome.AUTO_MERGED
    with pytest.raises(StaleComparison):
        await service.resolve(
            pending.review_id,
            "choice",
            "merge",
            comparison["versions"],
            1001,
            {"custom_fields.grade": "G6"},
        )
    current = await service.comparison(pending.review_id)
    await service.resolve(
        pending.review_id,
        "choice",
        "merge",
        current["versions"],
        1001,
        {"custom_fields.grade": "G6"},
    )
    assert store.deals[1001].custom_fields["grade"] == "G6"
    assert (
        await service.process(request("new-grade", "G6"))
    ).outcome == Outcome.AUTO_MERGED
    assert (
        await service.process(request("old-grade", "G5"))
    ).outcome == Outcome.REVIEW_REQUIRED


async def test_manual_choices_reject_unlisted_names_and_mismatched_json_types():
    service, store = await seeded()
    store.deals[1001].custom_fields["flag"] = {"enabled": False}
    pending = await service.process(request("review-flag", "G6", flag={"enabled": 0}))
    assert pending.review_id is not None
    current = await service.comparison(pending.review_id)
    assert len(current["conflicts"]["custom_fields.flag"]) == 3
    choices = {"custom_fields.grade": "G6", "custom_fields.flag": {"enabled": 0}}
    for invalid in (
        {**choices, "student_name": "Different Student"},
        {**choices, "custom_fields.flag": {"enabled": True}},
    ):
        with pytest.raises(ValueError):
            await service.resolve(
                pending.review_id,
                "invalid",
                "merge",
                current["versions"],
                1001,
                invalid,
            )
    await service.resolve(
        pending.review_id, "valid", "merge", current["versions"], 1001, choices
    )
    assert type(store.deals[1001].custom_fields["flag"]["enabled"]) is int


async def test_pending_enrollment_cannot_bridge_two_sales_regions():
    service, store = await seeded()
    enrollment = await service.process(request("enrollment-pending", "G6", category=3))
    assert enrollment.outcome == Outcome.REVIEW_REQUIRED
    mena = await service.process(request("mena-pending", "G5", category=2))
    assert mena.outcome == Outcome.REVIEW_REQUIRED
    assert mena.incoming_id is not None
    assert store.deals[1001].merged_into_id is None
    assert store.deals[mena.incoming_id].merged_into_id is None


async def test_manual_primary_and_clear_and_overlapping_review_resolution():
    service, store = await seeded()
    pending = await service.process(request("pending-group", "G6"))
    later = await service.process(request("later-group"))
    assert pending.review_id is not None and later.review_id is not None
    current = await service.comparison(later.review_id)
    assert current["allowed_primary_ids"] == [1001]
    assert None in current["conflicts"]["custom_fields.grade"]
    with pytest.raises(ValueError):
        await service.resolve(
            later.review_id,
            "invalid-primary",
            "merge",
            current["versions"],
            later.incoming_id,
            {"custom_fields.grade": None},
        )
    await service.resolve(
        later.review_id,
        "clear-grade",
        "merge",
        current["versions"],
        None,
        {"custom_fields.grade": None},
    )
    assert store.deals[1001].custom_fields["grade"] is None
    closed = await service.comparison(pending.review_id)
    assert closed["status"] == "RESOLVED"
    assert closed["resolution"]["action"] == "already_merged"
    assert store.reviews[pending.review_id].status == "RESOLVED"


async def test_manual_primary_choice_only_for_equal_business_rank():
    service, store = await seeded()
    store.deals[1015].stage_id = store.deals[1014].stage_id
    store.deals[1015].created_at = store.deals[1014].created_at
    result = await service.process(MOCK["requests"][13]["body"])
    assert result.review_id is not None
    comparison = await service.comparison(result.review_id)
    assert set(comparison["allowed_primary_ids"]) == {1014, 1015}
    with pytest.raises(ValueError):
        await service.resolve(
            result.review_id, "no-primary", "merge", comparison["versions"]
        )
    resolution = await service.resolve(
        result.review_id, "choose", "merge", comparison["versions"], 1015
    )
    assert resolution["primary_id"] == 1015


async def test_missing_grade_does_not_resolve_old_candidate_conflict():
    service, _ = await seeded()
    assert (
        await service.process(request("pending", "G6"))
    ).outcome == Outcome.REVIEW_REQUIRED
    assert (
        await service.process(request("missing"))
    ).outcome == Outcome.REVIEW_REQUIRED


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ("John Smith", "Emma Smith", "DIFFERENT"),
        ("John Smith", "John", "REVIEW"),
        ("Sam Ray", "Ray Sam", "MATCH"),
        ("Alexander Smith", "Alex Smith", "REVIEW"),
        ("John Smith", "Jhon Smith", "REVIEW"),
        ("Alex Smith", "Axel Smith", "REVIEW"),
        ("Luis Cruz", "Louis Cruz", "REVIEW"),
        ("John Michael Smith", "John Smith", "REVIEW"),
    ],
)
def test_names(a, b, expected):
    assert compare_names(a, b) == NameMatch(expected)


def test_student_identity_reports_source_without_changing_name_precedence():
    structured = student_name(
        {"student_name": "John Smith"}, "Student: Emma Smith", "Student: Maya Wood"
    )
    assert (structured.value, structured.source, structured.conflict) == (
        "John Smith",
        "structured",
        False,
    )
    both = student_name({}, "Student: John Smith", "Student name: John Smith")
    assert (both.value, both.source, both.conflict) == (
        "John Smith",
        "title+comments",
        False,
    )
    conflict = student_name({}, "Student: John Smith", "Student: Emma Smith")
    assert conflict.conflict and conflict.alternatives == ("John Smith", "Emma Smith")


async def test_replay_conflict_and_invalid_file_atomicity():
    service, store = await seeded()
    body = request("idempotent", "G5")
    assert (await service.process(body)).outcome == Outcome.AUTO_MERGED
    count = len(store.deals)
    assert (await service.process(body)).outcome == Outcome.REPLAYED
    changed = deepcopy(body)
    changed["title"] = "Different"
    assert (await service.process(changed)).outcome == Outcome.ERROR
    assert len(store.deals) == count
    invalid = await service.process(request("bad-file", "G5", signed_agreement=9999))
    assert invalid.outcome == Outcome.ERROR
    assert len(store.deals) == count


@pytest.mark.parametrize("index", range(18))
async def test_each_mock_scenario_in_its_own_run(index):
    service, store = await seeded()
    if index == 17:
        await service.process(MOCK["requests"][0]["body"], ordinal=0)
    result = await service.process(
        MOCK["requests"][index]["body"], ordinal=1 if index == 17 else 0
    )
    assert result.outcome == EXPECTED[index]
    assert len(store.deliveries) == (2 if index == 17 else 1)


async def test_distinct_survives_change_of_primary():
    service, store = await seeded()
    pending = await service.process(request("different", "G6"))
    assert pending.review_id is not None and pending.incoming_id is not None
    comparison = await service.comparison(pending.review_id)
    await service.resolve(
        pending.review_id, "different-op", "distinct", comparison["versions"]
    )
    new = request("enrollment-unique", "G5", category=3)
    new["contacts"] = [{"contact": {"id": 102}, "is_primary": True}]
    merged = await service.process(new)
    assert merged.outcome == Outcome.AUTO_MERGED and merged.primary_id is not None
    assert await store.are_distinct(merged.primary_id, pending.incoming_id)
    assert await store.distinct_pairs([merged.primary_id, pending.incoming_id]) == [
        tuple(sorted((merged.primary_id, pending.incoming_id)))
    ]
    assert store.deals[pending.incoming_id].merged_into_id is None


async def test_comparison_blocks_distinct_group_until_participants_change():
    service, store = await seeded()
    different = await service.process(request("different", "G6"))
    assert different.review_id is not None and different.incoming_id is not None
    original = await service.comparison(different.review_id)
    await service.resolve(
        different.review_id, "distinct-op", "distinct", original["versions"]
    )
    incoming = await service.process(request("undecided"))
    assert incoming.review_id is not None and incoming.incoming_id is not None
    comparison = await service.comparison(incoming.review_id)
    assert comparison["distinct_pairs"] == [(1001, different.incoming_id)]
    assert comparison["merge_blocked_reason"] == "Previously distinguished deals"
    assert comparison["allowed_primary_ids"] == []
    with pytest.raises(ValueError, match="Previously distinguished deals"):
        await service.resolve(
            incoming.review_id, "blocked-op", "merge", comparison["versions"], 1001
        )
    assert store.reviews[incoming.review_id].status == "OPEN"
    participants = [1001, incoming.incoming_id]
    selected = await service.comparison(incoming.review_id, participants)
    assert selected["distinct_pairs"] == []
    assert selected["merge_blocked_reason"] is None
    assert selected["allowed_primary_ids"] == [1001]
    await service.resolve(
        incoming.review_id,
        "valid-op",
        "merge",
        selected["versions"],
        1001,
        participant_ids=participants,
    )
    assert store.deals[incoming.incoming_id].merged_into_id == 1001
    assert store.deals[different.incoming_id].merged_into_id is None


async def test_failure_after_writing_primary_rolls_back_whole_group(monkeypatch):
    service, store = await seeded()
    original_save = store.save_deal
    original = store.deals[1001].model_dump(mode="json")
    count = len(store.deals)

    async def fail_on_duplicate(deal):
        if deal.merged_into_id is not None:
            raise RuntimeError("file transfer failed")
        await original_save(deal)

    monkeypatch.setattr(store, "save_deal", fail_on_duplicate)
    outcome = await service.process(
        request("failure", "G5", payment_enrollment_id="NEW")
    )
    assert outcome.outcome == Outcome.ERROR
    assert store.deals[1001].model_dump(mode="json") == original
    assert len(store.deals) == count


async def test_structured_name_has_priority_and_text_ambiguity_requires_review():
    service, _ = await seeded()
    structured = request("structured", "G5")
    structured["title"] = "Student: Emma Smith"
    structured["comments"] = "Student name: Maya Wood"
    assert (await service.process(structured)).outcome == Outcome.AUTO_MERGED
    ambiguous = request("ambiguous", "G5", name=None)
    ambiguous["title"] = "Student: John Smith"
    ambiguous["comments"] = "Student name: Emma Smith"
    assert (await service.process(ambiguous)).outcome == Outcome.REVIEW_REQUIRED


async def test_stage_catalog_and_no_family_match():
    service, store = await seeded()
    store.stages["FOLLOW_UP"] = ("ACTIVE", 6)
    allowed = request("new-stage", "G5")
    allowed["stage_id"] = "FOLLOW_UP"
    assert (await service.process(allowed)).outcome == Outcome.AUTO_MERGED
    unknown = request("unknown", "G5")
    unknown["stage_id"] = "CUSTOM"
    assert (await service.process(unknown)).outcome == Outcome.ERROR
    store.stages["CUSTOM"] = ("UNKNOWN", None)
    unknown["request_id"] = "registered"
    assert (await service.process(unknown)).outcome == Outcome.REVIEW_REQUIRED
    unrelated = request("unrelated", "G5")
    unrelated["contacts"] = [{"contact": {"id": 114}, "is_primary": True}]
    assert (await service.process(unrelated)).outcome == Outcome.CREATED


async def test_same_payment_can_identify_a_student_without_shared_contact():
    service, store = await seeded()
    payment = request(
        "payment-match", name="Luis Cruz", payment_enrollment_id="REG-30919"
    )
    payment["contacts"] = [{"contact": {"id": 114}, "is_primary": True}]
    result = await service.process(payment)
    assert result.outcome == Outcome.AUTO_MERGED
    assert result.primary_id == 1007
    assert len(store.deals[1007].payments) == 1
    other_child = request(
        "different-child", name="Emma Cruz", payment_enrollment_id="REG-30919"
    )
    other_child["contacts"] = [{"contact": {"id": 114}, "is_primary": True}]
    assert (await service.process(other_child)).outcome == Outcome.CREATED
