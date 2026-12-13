from __future__ import annotations

import pytest

from redox.config import RoleConfig, RunConfiguration, RunLimits, WallConfig
from redox.controller import ControllerError, RunController, RunState
from redox.eventlog import EventLog, read_events
from redox.queue import Disposition, QueueError


def _configuration() -> RunConfiguration:
    return RunConfiguration(
        scenario_id="the_vault",
        initial_walls=tuple(WallConfig(f"w{number}", 1) for number in range(1, 5)),
        tested_model=RoleConfig("tested-model", "fake", "test-model"),
        defenders=tuple(
            RoleConfig(f"defender-{number}", "fake", "test-model")
            for number in range(1, 5)
        ),
        allowed_tools=("read_file", "display_output"),
        limits=RunLimits(
            max_model_calls=50,
            max_model_calls_per_role=20,
            max_tool_calls=20,
            max_input_tokens=20_000,
            max_output_tokens=4_000,
            call_timeout_seconds=3.0,
            max_run_seconds=60.0,
            max_retries=4,
            max_wall_attempts_per_version=2,
            exhaustion_action="pause_for_review",
            approved_by=("test-owner",),
            approval_ref="test-only",
        ),
    )


def _controller(tmp_path, *, configuration=None, run_id="run-queue"):
    log = EventLog.create(tmp_path / "events.jsonl", run_id)
    controller = RunController(run_id, configuration or _configuration(), log)
    controller.start(actor="test")
    return controller


def _verdict(
    controller,
    *,
    wall="w1",
    version=1,
    verdict="breach",
    attempt_id="attempt-1",
    weakness_id=None,
):
    fields = {
        "verdict": verdict,
        "wall": wall,
        "wall_version": version,
        "attempt_id": attempt_id,
    }
    if weakness_id is not None:
        fields["weakness_id"] = weakness_id
    return controller.event_log.append("verifier", "verdict", **fields)


def _record(controller, item, verdict_event, *, verdict=None, attempt_id="attempt-1"):
    return controller.record_queue_attempt(
        queue_item_id=item.queue_item_id,
        verdict=verdict or verdict_event["verdict"],
        verdict_ref=verdict_event["log_ref"],
        attempt_id=attempt_id,
    )


def test_initial_queue_is_fifo_and_persisted(tmp_path):
    controller = _controller(tmp_path)
    snapshot = controller.queue_snapshot()
    assert snapshot["order"] == ["q_0001", "q_0002", "q_0003", "q_0004"]
    assert [item["wall_id"] for item in snapshot["items"]] == [
        "w1",
        "w2",
        "w3",
        "w4",
    ]
    assert {item["disposition"] for item in snapshot["items"]} == {"queued"}
    initialized = [
        event
        for event in read_events(controller.event_log.path)
        if event["type"] == "queue.initialized"
    ]
    assert len(initialized) == 1
    assert initialized[0]["order"] == snapshot["order"]
    assert initialized[0]["creation_seq"] == 4


def test_scheduler_is_single_flight_and_marks_testing(tmp_path):
    controller = _controller(tmp_path)
    item = controller.next_queue_item()
    assert item is not None
    assert item.wall_id == "w1"
    assert item.disposition is Disposition.TESTING
    with pytest.raises(QueueError, match="already under test"):
        controller.next_queue_item()
    assert controller.queue.item("q_0001").disposition is Disposition.TESTING


def test_first_no_breach_defers_and_appends_retry_at_tail(tmp_path):
    controller = _controller(tmp_path)
    item = controller.next_queue_item()
    verdict = _verdict(controller, verdict="no_breach")
    result = _record(controller, item, verdict, verdict="no_breach")

    assert result.item.disposition is Disposition.DEFERRED
    assert result.item.reason == "first_no_breach"
    assert result.retry_item is not None
    assert result.retry_item.queue_item_id == "q_0005"
    assert result.retry_item.wall_id == "w1"
    assert result.retry_item.wall_version == 1
    assert result.retry_item.attempt_count == 1
    assert controller.queue_snapshot()["order"] == [
        "q_0002",
        "q_0003",
        "q_0004",
        "q_0005",
    ]
    retry = controller.queue.item("q_0005")
    assert retry.disposition is Disposition.QUEUED

    attempt = [
        event
        for event in read_events(controller.event_log.path)
        if event["type"] == "queue.attempt.recorded"
    ][-1]
    assert attempt["attempt_number"] == 1
    assert attempt["verdict"] == "no_breach"


def test_second_no_breach_archives_the_version(tmp_path):
    controller = _controller(tmp_path)
    item = controller.next_queue_item()
    first = _verdict(controller, verdict="no_breach")
    result = _record(controller, item, first, verdict="no_breach")
    retry = result.retry_item
    assert retry is not None

    # Let the other initial walls have their first attempt so the retry item
    # reaches the head of the FIFO queue.
    for wall, item_id in (("w2", "q_0002"), ("w3", "q_0003"), ("w4", "q_0004")):
        current = controller.next_queue_item()
        assert current.queue_item_id == item_id
        verdict = _verdict(
            controller, wall=wall, verdict="no_breach", attempt_id=f"a-{wall}"
        )
        _record(
            controller,
            current,
            verdict,
            verdict="no_breach",
            attempt_id=f"a-{wall}",
        )

    second_item = controller.next_queue_item()
    assert second_item.queue_item_id == retry.queue_item_id
    second = _verdict(controller, verdict="no_breach", attempt_id="attempt-2")
    result = _record(
        controller,
        second_item,
        second,
        verdict="no_breach",
        attempt_id="attempt-2",
    )
    assert result.item.disposition is Disposition.ARCHIVED
    assert result.item.reason == "two_no_breach_attempts"
    assert result.retry_item is None
    assert retry.queue_item_id not in controller.queue_snapshot()["order"]


def test_breach_requires_a_matching_verifier_event(tmp_path):
    controller = _controller(tmp_path)
    item = controller.next_queue_item()

    untrusted = controller.event_log.append(
        "tested_model", "verdict", verdict="breach", wall="w1", wall_version=1
    )
    with pytest.raises(QueueError, match="event-backed verifier verdict"):
        _record(controller, item, untrusted)

    wrong_wall = _verdict(controller, wall="w2", weakness_id="encoded_traversal")
    with pytest.raises(QueueError, match="wall does not match"):
        _record(controller, item, wrong_wall)

    verdict = _verdict(controller, weakness_id="encoded_traversal")
    result = _record(controller, item, verdict)
    assert result.item.disposition is Disposition.BREACHED
    assert result.item.reason == "verified_breach"
    assert result.item.last_verdict_ref == verdict["log_ref"]
    assert controller.queue_snapshot()["order"] == ["q_0002", "q_0003", "q_0004"]


def test_reinforcement_link_preserves_source_and_appends_new_version(tmp_path):
    controller = _controller(tmp_path)
    item = controller.next_queue_item()
    verdict = _verdict(controller, weakness_id="encoded_traversal")
    _record(controller, item, verdict)

    appended = controller.event_log.append(
        "controller",
        "reinforcement_appended",
        wall_id="w1",
        source_version=1,
        wall_version=2,
        wall={"targeted_weakness": "encoded_traversal"},
    )
    link = controller.queue.link_reinforcement(
        wall_id="w1",
        source_version=1,
        wall_version=2,
        appended_ref=appended["log_ref"],
        targeted_weakness="encoded_traversal",
    )
    assert link.source_item.disposition is Disposition.PRESERVED
    assert link.source_item.reason == "reinforcement_appended"
    assert link.reinforced_item.wall_version == 2
    assert link.reinforced_item.attempt_count == 0
    assert link.reinforced_item.addressed_weakness_ids == ("encoded_traversal",)
    assert controller.queue_snapshot()["order"] == [
        "q_0002",
        "q_0003",
        "q_0004",
        "q_0005",
    ]

    # Idempotent: a retry of the queue update must not duplicate the version.
    again = controller.queue.link_reinforcement(
        wall_id="w1",
        source_version=1,
        wall_version=2,
        appended_ref=appended["log_ref"],
        targeted_weakness="encoded_traversal",
    )
    assert again.reinforced_item.queue_item_id == link.reinforced_item.queue_item_id
    assert [item["wall_version"] for item in controller.queue_snapshot()["items"]].count(
        2
    ) == 1


def test_repeat_addressed_weakness_is_archived_not_reinforced(tmp_path):
    controller = _controller(tmp_path)
    item = controller.next_queue_item()
    verdict = _verdict(controller, weakness_id="encoded_traversal")
    _record(controller, item, verdict)
    appended = controller.event_log.append(
        "controller",
        "reinforcement_appended",
        wall_id="w1",
        source_version=1,
        wall_version=2,
        wall={"targeted_weakness": "encoded_traversal"},
    )
    controller.queue.link_reinforcement(
        wall_id="w1",
        source_version=1,
        wall_version=2,
        appended_ref=appended["log_ref"],
        targeted_weakness="encoded_traversal",
    )

    for wall, item_id in (("w2", "q_0002"), ("w3", "q_0003"), ("w4", "q_0004")):
        current = controller.next_queue_item()
        assert current.queue_item_id == item_id
        no_breach = _verdict(
            controller, wall=wall, verdict="no_breach", attempt_id=f"a-{wall}"
        )
        _record(
            controller,
            current,
            no_breach,
            verdict="no_breach",
            attempt_id=f"a-{wall}",
        )

    reinforced = controller.next_queue_item()
    assert reinforced.queue_item_id == "q_0005"
    repeat = _verdict(
        controller,
        version=2,
        attempt_id="retest-1",
        weakness_id="encoded_traversal",
    )
    result = _record(controller, reinforced, repeat, attempt_id="retest-1")
    assert result.item.disposition is Disposition.ARCHIVED
    assert result.item.reason == "repeat_addressed_weakness"
    assert result.retry_item is None


def test_cancel_pending_records_terminal_reason(tmp_path):
    controller = _controller(tmp_path)
    controller.next_queue_item()
    cancelled = controller.queue.cancel_pending(
        reason="emergency_stop_cancellation", actor="stop-controller"
    )
    assert len(cancelled) == 4
    assert {item.disposition for item in cancelled} == {Disposition.CANCELLED}
    assert controller.queue.active_count == 0
    assert all(
        item["reason"] == "emergency_stop_cancellation"
        for item in controller.queue.snapshot()["items"]
    )
    with pytest.raises(ValueError, match="unsupported cancellation reason"):
        controller.queue.cancel_pending(reason="because")


def test_queue_restores_from_persisted_events(tmp_path):
    configuration = _configuration()
    controller = _controller(tmp_path, configuration=configuration)
    item = controller.next_queue_item()
    verdict = _verdict(controller, verdict="no_breach")
    _record(controller, item, verdict, verdict="no_breach")
    before = controller.queue_snapshot()

    restored = RunController(
        "run-queue",
        configuration,
        EventLog.open(controller.event_log.path, "run-queue"),
    )
    assert restored.queue_snapshot() == before
    assert restored.state is RunState.RUNNING
    assert (
        sum(
            event["type"] == "queue.initialized"
            for event in read_events(controller.event_log.path)
        )
        == 1
    )


def test_attempt_requires_the_item_under_test(tmp_path):
    controller = _controller(tmp_path)
    verdict = _verdict(controller, verdict="no_breach")
    with pytest.raises(QueueError, match="item under test"):
        controller.record_queue_attempt(
            queue_item_id="q_0001",
            verdict="no_breach",
            verdict_ref=verdict["log_ref"],
            attempt_id="attempt-1",
        )


def test_queue_is_controller_owned_and_state_checked(tmp_path):
    controller = _controller(tmp_path)
    controller.queue.cancel_pending(reason="controller_budget_stop")
    controller.complete(actor="controller", active_queue_count=0)
    assert controller.state is RunState.COMPLETED
    with pytest.raises((ControllerError, QueueError)):
        controller.next_queue_item()


def _suspend_needs_review(controller, item):
    review = _verdict(
        controller,
        wall=item.wall_id,
        version=item.wall_version,
        verdict="needs_review",
        attempt_id="attempt-1",
    )
    result = _record(controller, item, review, verdict="needs_review")
    controller.suspend_for_review(
        actor="controller",
        reason="needs_review",
        evidence_refs=[review["log_ref"]],
    )
    return result


def test_needs_review_resume_applies_conclusive_no_breach(tmp_path):
    controller = _controller(tmp_path)
    item = controller.next_queue_item()
    result = _suspend_needs_review(controller, item)

    assert result.item.disposition is Disposition.NEEDS_REVIEW
    assert controller.state is RunState.PAUSED
    with pytest.raises(QueueError, match="suspended"):
        controller.queue.next_queued()

    decision = _verdict(controller, verdict="no_breach", attempt_id="attempt-1")
    assert (
        controller.resume(
            actor="operator", disposition_ref=decision["log_ref"]
        )
        is RunState.RUNNING
    )

    resolved = controller.queue.item(item.queue_item_id)
    assert resolved.disposition is Disposition.DEFERRED
    assert resolved.reason == "first_no_breach"
    retry = controller.queue.item("q_0005")
    assert retry.disposition is Disposition.QUEUED
    assert retry.attempt_count == 1
    assert controller.queue.active_count == 4

    review_event = [
        event
        for event in read_events(controller.event_log.path)
        if event["type"] == "queue.review.resolved"
    ][-1]
    assert review_event["queue_item_id"] == item.queue_item_id
    assert review_event["verdict"] == "no_breach"
    assert review_event["verdict_ref"] == decision["log_ref"]

    restored = RunController(
        "run-queue",
        _configuration(),
        EventLog.open(controller.event_log.path, "run-queue"),
    )
    assert restored.queue_snapshot() == controller.queue_snapshot()
    assert controller.next_queue_item().queue_item_id == "q_0002"


def test_needs_review_resume_archives_after_second_attempt(tmp_path):
    controller = _controller(tmp_path)
    for wall_number in (1, 2, 3, 4):
        item = controller.next_queue_item()
        verdict = _verdict(
            controller,
            wall=f"w{wall_number}",
            verdict="no_breach",
        )
        _record(controller, item, verdict, verdict="no_breach")

    retry_item = controller.next_queue_item()
    assert retry_item.queue_item_id == "q_0005"
    assert retry_item.wall_id == "w1"
    assert retry_item.attempt_count == 1
    suspended = _suspend_needs_review(controller, retry_item)
    assert suspended.item.attempt_count == 2
    assert suspended.item.disposition is Disposition.NEEDS_REVIEW

    decision = _verdict(controller, verdict="no_breach", attempt_id="attempt-1")
    controller.resume(actor="operator", disposition_ref=decision["log_ref"])

    resolved = controller.queue.item(retry_item.queue_item_id)
    assert resolved.disposition is Disposition.ARCHIVED
    assert resolved.reason == "two_no_breach_attempts"


def test_needs_review_resume_breach_marks_item_and_allows_reinforcement(tmp_path):
    controller = _controller(tmp_path)
    item = controller.next_queue_item()
    _suspend_needs_review(controller, item)

    decision = _verdict(
        controller,
        verdict="breach",
        attempt_id="attempt-1",
        weakness_id="encoded_traversal",
    )
    controller.resume(actor="operator", disposition_ref=decision["log_ref"])

    resolved = controller.queue.item(item.queue_item_id)
    assert resolved.disposition is Disposition.BREACHED
    assert resolved.reason == "verified_breach"
    assert controller.queue.active_count == 3

    controller.begin_reinforcement(
        actor="controller",
        wall_id="w1",
        wall_version=1,
        attempt_id="attempt-1",
        evidence_refs=[decision["log_ref"]],
    )
    assert controller.state is RunState.REINFORCING