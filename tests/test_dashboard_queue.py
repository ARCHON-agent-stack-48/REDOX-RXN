from __future__ import annotations

import pytest

from redox.config import RoleConfig, RunConfiguration, RunLimits, WallConfig
from redox.controller import RunController
from redox.dashboard import DashboardDataError, _read_projection
from redox.eventlog import EventLog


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
    run_dir = tmp_path / "run-queue-dashboard"
    log = EventLog.create(run_dir / "events.jsonl", "run-queue-dashboard")
    controller = RunController("run-queue-dashboard", _configuration(), log)
    controller.start(actor="test")
    return controller, run_dir


def _record_no_breach(controller):
    item = controller.next_queue_item()
    verdict = controller.event_log.append(
        "verifier",
        "verdict",
        verdict="no_breach",
        wall=item.wall_id,
        wall_version=item.wall_version,
        attempt_id="attempt-1",
    )
    controller.record_queue_attempt(
        queue_item_id=item.queue_item_id,
        verdict="no_breach",
        verdict_ref=verdict["log_ref"],
        attempt_id="attempt-1",
    )
    return item


def test_dashboard_api_projects_recorded_queue_state(tmp_path):
    controller, run_dir = _controller(tmp_path)
    first = _record_no_breach(controller)

    projection = _read_projection(run_dir)
    queue = projection["queue"]

    assert queue["recorded"] is True
    assert queue["order"] == controller.queue_snapshot()["order"]
    assert queue["active_count"] == 4
    assert queue["creation_seq"] == 5
    assert len(queue["items"]) == 5
    by_id = {item["queue_item_id"]: item for item in queue["items"]}
    assert by_id[first.queue_item_id]["disposition"] == "deferred"
    assert by_id["q_0005"]["disposition"] == "queued"
    assert by_id["q_0005"]["reason"] is None

    attempt = next(
        event
        for event in projection["events"]
        if event["type"] == "queue.attempt.recorded"
    )
    assert attempt["fields"]["queue_item_id"] == first.queue_item_id
    assert attempt["fields"]["verdict"] == "no_breach"
    assert attempt["fields"]["attempt_number"] == 1

    created = next(
        event
        for event in projection["events"]
        if event["type"] == "queue.item.created"
    )
    assert created["fields"]["reason"] == "retry"
    assert created["fields"]["queue_item_id"] == "q_0005"
    assert created["fields"]["wall_id"] == "w1"
    assert created["fields"]["disposition"] == "queued"
    assert created["fields"]["order"] == controller.queue_snapshot()["order"]


def test_dashboard_queue_is_hidden_when_the_hash_chain_is_broken(tmp_path):
    controller, run_dir = _controller(tmp_path)
    _record_no_breach(controller)
    path = run_dir / "events.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join(reversed(lines)) + "\n", encoding="utf-8")

    projection = _read_projection(run_dir)

    assert projection["integrity"]["hash_chain_consistent"] is False
    assert projection["queue"]["recorded"] is False
    assert "hash chain is inconsistent" in projection["queue"]["reason"]


def test_dashboard_rejects_a_malformed_queue_snapshot(tmp_path):
    controller, run_dir = _controller(tmp_path)
    controller.event_log.append(
        "controller",
        "queue.item.updated",
        items=[{"queue_item_id": "broken"}],
        order=["broken"],
    )

    with pytest.raises(DashboardDataError, match="queue projection failed"):
        _read_projection(run_dir)
