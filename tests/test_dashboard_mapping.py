from __future__ import annotations

import copy

import pytest

from redox.config import RoleConfig, RunConfiguration, RunLimits, WallConfig
from redox.controller import RunController
from redox.dashboard_view import (
    DASHBOARD_SCHEMA_VERSION,
    DashboardProjectionError,
    project_dashboard,
)
from redox.eventlog import EventLog, read_events
from redox.queue import project_queue_events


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
            max_model_calls=20,
            max_model_calls_per_role=5,
            max_tool_calls=10,
            max_input_tokens=2_000,
            max_output_tokens=500,
            call_timeout_seconds=2.0,
            max_run_seconds=30.0,
            max_retries=4,
            max_wall_attempts_per_version=2,
            exhaustion_action="pause_for_review",
            approved_by=("test-owner",),
            approval_ref="test-only",
        ),
    )


def _controller(tmp_path):
    log = EventLog.create(tmp_path / "events.jsonl", "run-dashboard")
    controller = RunController("run-dashboard", _configuration(), log)
    controller.start(actor="test")
    return controller


def _no_breach_event(controller, *, wall="w1", version=1, attempt_id="attempt-1"):
    return controller.event_log.append(
        "verifier",
        "verdict",
        verdict="no_breach",
        wall=wall,
        wall_version=version,
        attempt_id=attempt_id,
    )


def _finished_controller(tmp_path):
    controller = _controller(tmp_path)
    item = controller.next_queue_item()
    verdict = _no_breach_event(controller)
    controller.record_queue_attempt(
        queue_item_id=item.queue_item_id,
        verdict="no_breach",
        verdict_ref=verdict["log_ref"],
        attempt_id="attempt-1",
    )
    controller.queue.cancel_pending(reason="controller_budget_stop")
    controller.complete(actor="test", active_queue_count=0)
    return controller, verdict


def test_dashboard_projection_maps_run_queue_and_timeline_to_events(tmp_path):
    controller, verdict = _finished_controller(tmp_path)
    events = read_events(controller.event_log.path)

    view = project_dashboard(events)

    assert view["schema_version"] == DASHBOARD_SCHEMA_VERSION
    assert view["run"]["run_id"] == "run-dashboard"
    assert view["run"]["state"] == "completed"
    assert view["run"]["terminal_reason"] == "queue_empty"
    assert view["run"]["config_digest"] == controller.configuration.digest
    assert view["run"]["wall_ids"] == ["w1", "w2", "w3", "w4"]
    assert view["run"]["last_event_id"] == events[-1]["event_id"]
    assert view["queue"] == project_queue_events(events)
    assert view["queue"]["active_count"] == 0
    assert view["queue"]["order"] == []

    assert [entry["event_id"] for entry in view["timeline"]] == [
        event["event_id"] for event in events
    ]
    assert [entry["log_ref"] for entry in view["timeline"]] == [
        event["log_ref"] for event in events
    ]
    assert all(entry["ts"] == event["ts"] for entry, event in zip(view["timeline"], events))

    attempt = next(
        entry
        for entry in view["timeline"]
        if entry["type"] == "queue.attempt.recorded"
    )
    assert attempt["status"] == "no_breach"
    assert attempt["summary"]["verdict"] == "no_breach"
    assert attempt["summary"]["attempt_number"] == 1
    assert verdict["log_ref"] in attempt["evidence_refs"]

    completed = next(
        entry
        for entry in view["timeline"]
        if entry["type"] == "run_state_changed"
        and entry["status"] == "completed"
    )
    assert completed["summary"]["state_after"] == "completed"

    created = next(
        entry
        for entry in view["timeline"]
        if entry["type"] == "queue.item.created"
    )
    assert created["summary"]["reason"] == "retry"
    assert created["summary"]["item"]["wall_id"] == "w1"
    assert created["summary"]["item"]["disposition"] == "queued"
    assert created["summary"]["order"][-1] == created["summary"]["item"]["queue_item_id"]


def test_dashboard_projection_is_order_independent_and_deduplicates(tmp_path):
    controller, _ = _finished_controller(tmp_path)
    events = read_events(controller.event_log.path)

    expected = project_dashboard(events)
    assert project_dashboard(reversed(events)) == expected
    assert project_dashboard(events + [events[-1]]) == expected

    with pytest.raises(DashboardProjectionError, match="conflicting event at sequence"):
        project_dashboard(events + [{**events[-1], "event_id": "evt_conflict"}])

    with pytest.raises(DashboardProjectionError, match="conflicting event_id"):
        project_dashboard(
            events + [{**events[-1], "seq": events[-1]["seq"] + 1}]
        )


def test_dashboard_projection_rejects_a_broken_chain(tmp_path):
    controller, _ = _finished_controller(tmp_path)
    events = copy.deepcopy(read_events(controller.event_log.path))
    events[3]["status"] = "tampered"

    with pytest.raises(DashboardProjectionError, match="SEAL BROKEN"):
        project_dashboard(events)


def test_dashboard_projection_requires_run_configuration_and_valid_queue(tmp_path):
    manual = EventLog.create(tmp_path / "manual.jsonl", "run-dashboard")
    manual.append(
        "controller",
        "queue.initialized",
        items=[],
        order=[],
        creation_seq=0,
        attempt_limit=2,
    )
    with pytest.raises(DashboardProjectionError, match="run_configured"):
        project_dashboard(read_events(manual.path))

    controller, _ = _finished_controller(tmp_path)
    with pytest.raises(DashboardProjectionError, match="SEAL BROKEN"):
        project_dashboard(read_events(controller.event_log.path)[1:])

    controller.event_log.append(
        "controller",
        "queue.item.updated",
        items=[{"queue_item_id": "broken"}],
        order=["broken"],
    )
    with pytest.raises(DashboardProjectionError, match="queue projection failed"):
        project_dashboard(read_events(controller.event_log.path))


def test_dashboard_timeline_omits_unlisted_payload_fields(tmp_path):
    controller, _ = _finished_controller(tmp_path)
    controller.event_log.append(
        "controller",
        "dashboard.redaction_test",
        wall_id="w1",
        raw_prompt="CANARY-DASHBOARD-LEAK",
        nested={"private": "CANARY-NESTED"},
        failed_roles=["defender-1"],
    )

    view = project_dashboard(read_events(controller.event_log.path))
    entry = next(
        item
        for item in view["timeline"]
        if item["type"] == "dashboard.redaction_test"
    )

    assert entry["summary"]["wall_id"] == "w1"
    assert "raw_prompt" not in entry["summary"]
    assert "nested" not in entry["summary"]
    assert "failed_roles" not in entry["summary"]
    serialized = repr(view)
    assert "CANARY-DASHBOARD-LEAK" not in serialized
    assert "CANARY-NESTED" not in serialized
