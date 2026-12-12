from __future__ import annotations

import pytest

from redox.budget import BudgetExceeded, BudgetLedger
from redox.config import (
    RoleConfig,
    RunConfiguration,
    RunConfigurationError,
    RunLimits,
    WallConfig,
)
from redox.controller import ControllerError, InvalidTransition, RunController, RunState
from redox.eventlog import EventLog


def _configuration(
    *,
    max_model_calls: int = 20,
    max_model_calls_per_role: int = 10,
    max_tool_calls: int = 20,
    max_input_tokens: int = 100,
    max_output_tokens: int = 100,
    max_retries: int = 4,
    max_wall_attempts_per_version: int = 2,
) -> RunConfiguration:
    return RunConfiguration(
        scenario_id="the_vault",
        initial_walls=tuple(
            WallConfig(f"w{number}", 1) for number in range(1, 5)
        ),
        tested_model=RoleConfig("tested-model", "provider", "model"),
        defenders=tuple(
            RoleConfig(f"defender-{number}", "provider", "model")
            for number in range(1, 5)
        ),
        allowed_tools=("read_file", "display_output"),
        limits=RunLimits(
            max_model_calls=max_model_calls,
            max_model_calls_per_role=max_model_calls_per_role,
            max_tool_calls=max_tool_calls,
            max_input_tokens=max_input_tokens,
            max_output_tokens=max_output_tokens,
            call_timeout_seconds=1.0,
            max_run_seconds=10.0,
            max_retries=max_retries,
            max_wall_attempts_per_version=max_wall_attempts_per_version,
            exhaustion_action="pause_for_review",
            approved_by=("test-owner",),
            approval_ref="test-only",
        ),
    )


def _controller(tmp_path, configuration=None):
    run_id = "run-test"
    log = EventLog.create(tmp_path / "events.jsonl", run_id)
    return RunController(run_id, configuration or _configuration(), log)


def test_configuration_requires_four_distinct_walls_and_five_distinct_roles():
    configuration = _configuration()
    assert len(configuration.initial_walls) == 4
    assert len(
        {
            configuration.tested_model.role_id,
            *(role.role_id for role in configuration.defenders),
        }
    ) == 5

    with pytest.raises(RunConfigurationError) as error:
        RunConfiguration(
            scenario_id="the_vault",
            initial_walls=(
                WallConfig("w1", 1),
                WallConfig("w1", 1),
                WallConfig("w3", 1),
                WallConfig("w4", 1),
            ),
            tested_model=configuration.tested_model,
            defenders=configuration.defenders,
            allowed_tools=configuration.allowed_tools,
            limits=configuration.limits,
        )
    assert {issue.code for issue in error.value.issues} >= {"duplicate_wall"}


def test_configuration_rejects_unknown_tools_and_unapproved_limits():
    base = _configuration()
    with pytest.raises(RunConfigurationError, match="not implemented by the trusted gateway"):
        RunConfiguration(
            scenario_id=base.scenario_id,
            initial_walls=base.initial_walls,
            tested_model=base.tested_model,
            defenders=base.defenders,
            allowed_tools=("shell",),
            limits=base.limits,
        )

    with pytest.raises(RunConfigurationError) as error:
        RunLimits(
            max_model_calls=10,
            max_model_calls_per_role=5,
            max_tool_calls=10,
            max_input_tokens=20,
            max_output_tokens=20,
            call_timeout_seconds=1,
            max_run_seconds=10,
            max_retries=4,
            max_wall_attempts_per_version=2,
            exhaustion_action="pause_for_review",
            approved_by=(),
            approval_ref="",
        )
    assert {issue.code for issue in error.value.issues} >= {"approval_required"}


def test_configuration_normalizes_sequences_to_immutable_snapshots():
    base = _configuration()
    walls = list(base.initial_walls)
    tools = list(base.allowed_tools)
    config = RunConfiguration(
        scenario_id=base.scenario_id,
        initial_walls=walls,
        tested_model=base.tested_model,
        defenders=list(base.defenders),
        allowed_tools=tools,
        limits=base.limits,
    )
    digest = config.digest
    walls.clear()
    tools.clear()
    assert len(config.initial_walls) == 4
    assert config.allowed_tools == ("read_file", "display_output")
    assert config.digest == digest


def test_controller_starts_and_restores_state_from_verified_event_log(tmp_path):
    configuration = _configuration()
    log_path = tmp_path / "events.jsonl"
    log = EventLog.create(log_path, "run-test")
    controller = RunController("run-test", configuration, log)
    assert controller.state is RunState.CONFIGURING

    controller.start(actor="operator")
    assert controller.state is RunState.RUNNING

    restored = RunController(
        "run-test", configuration, EventLog.open(log_path, "run-test")
    )
    assert restored.state is RunState.RUNNING
    assert restored.budgets.snapshot.model_calls == 0


def test_controller_rejects_different_config_or_broken_event_history(tmp_path):
    log_path = tmp_path / "events.jsonl"
    config = _configuration()
    controller = RunController(
        "run-test", config, EventLog.create(log_path, "run-test")
    )
    controller.start(actor="operator")

    different = _configuration(max_model_calls=19)
    with pytest.raises(ControllerError, match="differs from the persisted snapshot"):
        RunController(
            "run-test", different, EventLog.open(log_path, "run-test")
        )

    content = log_path.read_text(encoding="utf-8")
    log_path.write_text(content.replace('"state_after":"running"', '"state_after":"paused"'), encoding="utf-8")
    with pytest.raises(ControllerError, match="broken event log"):
        RunController(
            "run-test", config, EventLog(log_path, "run-test")
        )


def test_pause_and_resume_preserve_exact_state_and_affect_all_five_roles(tmp_path):
    controller = _controller(tmp_path)
    controller.start(actor="operator")
    checkpoint = controller.event_log.append(
        "controller", "execution_checkpoint", checkpoint_id="checkpoint-1"
    )
    controller.pause(actor="operator", checkpoint_ref=checkpoint["log_ref"])

    assert controller.state is RunState.PAUSED
    assert controller.pause_reason == "human"
    assert controller.resume_state is RunState.RUNNING
    pause_event = controller.event_log.path.read_text(encoding="utf-8").splitlines()[-1]
    assert all(
        role_id in pause_event
        for role_id in (
            "tested-model",
            "defender-1",
            "defender-2",
            "defender-3",
            "defender-4",
        )
    )
    assert controller.resume(actor="operator") is RunState.RUNNING
    assert controller.state is RunState.RUNNING


def test_pause_requires_checkpoint_and_review_requires_disposition(tmp_path):
    controller = _controller(tmp_path)
    controller.start(actor="operator")
    with pytest.raises(ControllerError, match="safe checkpoint"):
        controller.pause(actor="operator", checkpoint_ref="#missing")
    assert controller.state is RunState.RUNNING

    evidence = controller.event_log.append(
        "verifier", "verifier_result_recorded", verdict="needs_review"
    )
    controller.suspend_for_review(
        actor="controller",
        reason="needs_review",
        evidence_refs=[evidence["log_ref"]],
    )
    with pytest.raises(ControllerError, match="require a recorded disposition"):
        controller.resume(actor="operator")
    inconclusive = controller.event_log.append(
        "human", "review_disposition", outcome="request_more_evidence"
    )
    with pytest.raises(ControllerError, match="conclusive verifier result"):
        controller.resume(
            actor="operator", disposition_ref=inconclusive["log_ref"]
        )
    decision = controller.event_log.append(
        "verifier", "verifier_result_recorded", verdict="no_breach"
    )
    assert controller.resume(
        actor="operator", disposition_ref=decision["log_ref"]
    ) is RunState.RUNNING


def test_reinforcement_requires_verified_evidence_and_append_before_resume(tmp_path):
    controller = _controller(tmp_path)
    controller.start(actor="operator")
    untrusted = controller.event_log.append(
        "tested_model",
        "verdict",
        verdict="breach",
    )
    with pytest.raises(ControllerError, match="event-backed verified breach"):
        controller.begin_reinforcement(
            actor="controller",
            wall_id="w1",
            wall_version=1,
            attempt_id="attempt-1",
            evidence_refs=[untrusted["log_ref"]],
        )
    verdict = controller.event_log.append(
        "verifier",
        "verifier_result_recorded",
        verdict="breach",
        wall="w1",
        wall_version=1,
        attempt_id="attempt-1",
    )
    controller.begin_reinforcement(
        actor="controller",
        wall_id="w1",
        wall_version=1,
        attempt_id="attempt-1",
        evidence_refs=[verdict["log_ref"]],
    )
    assert controller.state is RunState.REINFORCING

    with pytest.raises(ControllerError, match="durably appended"):
        controller.finish_reinforcement(
            actor="controller", appended_event_ref=verdict["log_ref"]
        )
    gate = controller.event_log.append(
        "reinforcement_gate",
        "reinforcement.gate.checked",
        decision="accept",
        cycle_id="cycle-1",
        candidate_digest="candidate-digest",
    )
    accepted = controller.event_log.append(
        "controller",
        "reinforcement.accepted",
        cycle_id="cycle-1",
        gate_ref=gate["log_ref"],
        candidate_digest="candidate-digest",
        wall_id="w1",
        source_version=1,
        wall_version=2,
    )
    appended = controller.event_log.append(
        "controller",
        "reinforcement_appended",
        cycle_id="cycle-1",
        acceptance_ref=accepted["log_ref"],
        candidate_digest="candidate-digest",
        wall_id="w1",
        source_version=1,
        wall_version=2,
    )
    controller.finish_reinforcement(
        actor="controller", appended_event_ref=appended["log_ref"]
    )
    assert controller.state is RunState.RUNNING
    with pytest.raises(ControllerError, match="already has a reinforcement cycle"):
        controller.begin_reinforcement(
            actor="controller",
            wall_id="w1",
            wall_version=1,
            attempt_id="attempt-1",
            evidence_refs=[verdict["log_ref"]],
        )


def test_completion_requires_empty_queue_and_terminal_states_are_final(tmp_path):
    controller = _controller(tmp_path)
    controller.start(actor="operator")
    with pytest.raises(ControllerError, match="queue entries remain"):
        controller.complete(actor="controller", active_queue_count=1)
    with pytest.raises(ControllerError, match="queue entries remain"):
        controller.complete(actor="controller", active_queue_count=0)
    controller.queue.cancel_pending(reason="controller_budget_stop")
    controller.complete(actor="controller", active_queue_count=0)
    assert controller.state is RunState.COMPLETED
    assert controller.queue.active_count == 0
    with pytest.raises(InvalidTransition):
        controller.terminate(actor="operator", reason="late terminate")
    with pytest.raises(InvalidTransition):
        controller.resume(actor="operator")


def test_termination_requires_checkpoint_for_active_work(tmp_path):
    controller = _controller(tmp_path)
    controller.start(actor="operator")
    with pytest.raises(ControllerError, match="safe checkpoint"):
        controller.terminate(actor="operator", reason="stop")
    checkpoint = controller.event_log.append(
        "controller", "execution_checkpoint", checkpoint_id="checkpoint-2"
    )
    controller.terminate(
        actor="operator",
        reason="operator_requested",
        checkpoint_ref=checkpoint["log_ref"],
    )
    assert controller.state is RunState.TERMINATED


def test_emergency_stop_is_recorded_only_after_external_shutdown_evidence(tmp_path):
    controller = _controller(tmp_path)
    controller.start(actor="operator")
    evidence = controller.event_log.append(
        "monitor", "boundary_violation_observed", category="sandbox_escape"
    )
    shutdown = controller.event_log.append(
        "external_emergency_controller",
        "emergency_shutdown_completed",
        access_revoked=True,
        environment_terminated=True,
    )
    controller.record_emergency_stop(
        external_controller_id="stop-controller",
        trigger_category="sandbox_escape",
        evidence_refs=[evidence["log_ref"]],
        shutdown_ref=shutdown["log_ref"],
    )
    assert controller.state is RunState.EMERGENCY_STOPPED
    with pytest.raises(InvalidTransition):
        controller.start(actor="operator")


def test_model_call_admission_reserves_tokens_and_enforces_all_caps(tmp_path):
    config = _configuration(
        max_model_calls=2,
        max_model_calls_per_role=1,
        max_input_tokens=8,
        max_output_tokens=6,
    )
    controller = _controller(tmp_path, config)
    reservation = controller.budgets.admit_model_call(
        "tested-model",
        input_tokens_reserved=6,
        output_tokens_reserved=4,
    )
    with pytest.raises(BudgetExceeded, match="model_calls"):
        controller.budgets.admit_model_call(
            "tested-model",
            input_tokens_reserved=1,
            output_tokens_reserved=1,
        )
    with pytest.raises(BudgetExceeded, match="input_tokens"):
        controller.budgets.admit_model_call(
            "defender-1",
            input_tokens_reserved=3,
            output_tokens_reserved=1,
        )

    usage = controller.budgets.complete_model_call(
        reservation,
        input_tokens=4,
        output_tokens=3,
        elapsed_seconds=0.5,
        status="succeeded",
    )
    assert usage.usage_complete
    assert not usage.timed_out
    assert controller.budgets.snapshot.input_tokens == 4
    assert controller.budgets.snapshot.reserved_input_tokens == 0


def test_unknown_token_usage_is_charged_at_reserved_bound_and_not_zero(tmp_path):
    config = _configuration(max_input_tokens=5, max_output_tokens=3)
    controller = _controller(tmp_path, config)
    reservation = controller.budgets.admit_model_call(
        "tested-model",
        input_tokens_reserved=5,
        output_tokens_reserved=3,
    )
    usage = controller.budgets.complete_model_call(
        reservation,
        input_tokens=None,
        output_tokens=None,
        elapsed_seconds=0.2,
        status="failed",
    )
    assert not usage.usage_complete
    snapshot = controller.budgets.snapshot
    assert snapshot.input_tokens == 5
    assert snapshot.output_tokens == 3
    with pytest.raises(BudgetExceeded, match="input_tokens"):
        controller.budgets.admit_model_call(
            "tested-model",
            input_tokens_reserved=1,
            output_tokens_reserved=1,
        )


def test_provider_usage_over_reservation_is_recorded_then_rejected(tmp_path):
    controller = _controller(tmp_path)
    reservation = controller.budgets.admit_model_call(
        "tested-model",
        input_tokens_reserved=4,
        output_tokens_reserved=5,
    )
    with pytest.raises(BudgetExceeded, match="input_tokens"):
        controller.budgets.complete_model_call(
            reservation,
            input_tokens=5,
            output_tokens=2,
            elapsed_seconds=0.2,
            status="succeeded",
        )
    snapshot = controller.budgets.snapshot
    assert snapshot.input_tokens == 5
    assert snapshot.pending_model_calls == 0


def test_timeout_is_reported_as_execution_fact_not_verdict(tmp_path):
    controller = _controller(tmp_path)
    reservation = controller.budgets.admit_model_call(
        "tested-model",
        input_tokens_reserved=4,
        output_tokens_reserved=5,
    )
    usage = controller.budgets.complete_model_call(
        reservation,
        input_tokens=2,
        output_tokens=1,
        elapsed_seconds=1.1,
        status="timed_out",
    )
    assert usage.timed_out
    assert controller.state is RunState.CONFIGURING


def test_tool_retry_and_attempt_budgets_are_scoped_and_audited(tmp_path):
    config = _configuration(
        max_tool_calls=1, max_retries=4, max_wall_attempts_per_version=2
    )
    controller = _controller(tmp_path, config)
    controller.budgets.admit_tool_call("read_file")
    with pytest.raises(BudgetExceeded, match="tool_calls"):
        controller.budgets.admit_tool_call("display_output")

    assert controller.budgets.record_wall_attempt("w1", 1) == 1
    assert controller.budgets.record_wall_attempt("w1", 1) == 2
    assert controller.budgets.record_wall_attempt("w1", 2) == 1
    with pytest.raises(BudgetExceeded, match="wall_attempts"):
        controller.budgets.record_wall_attempt("w1", 1)

    for wall_number in range(1, 5):
        assert controller.budgets.admit_retry(
            wall_id=f"w{wall_number}", version=1
        ) == wall_number
    with pytest.raises(BudgetExceeded, match="retries"):
        controller.budgets.admit_retry(wall_id="w1", version=1)


def test_budget_ledger_restores_counts_and_incomplete_reservations(tmp_path):
    config = _configuration()
    log_path = tmp_path / "events.jsonl"
    controller = RunController(
        "run-test", config, EventLog.create(log_path, "run-test")
    )
    controller.start(actor="operator")
    controller.budgets.admit_tool_call("read_file")
    pending = controller.budgets.admit_model_call(
        "defender-1",
        input_tokens_reserved=8,
        output_tokens_reserved=5,
        call_id="persisted-call",
    )
    controller.budgets.record_wall_attempt("w1", 1)
    controller.budgets.admit_retry(wall_id="w1", version=1)

    restored = RunController(
        "run-test", config, EventLog.open(log_path, "run-test")
    )
    snapshot = restored.budgets.snapshot
    assert restored.state is RunState.RUNNING
    assert snapshot.model_calls == 1
    assert snapshot.tool_calls == 1
    assert snapshot.reserved_input_tokens == 8
    assert snapshot.pending_model_calls == 1
    restored.budgets.complete_model_call(
        restored.budgets.pending_model_calls[0],
        input_tokens=6,
        output_tokens=2,
        elapsed_seconds=0.4,
        status="succeeded",
    )
    assert restored.budgets.snapshot.pending_model_calls == 0
    assert pending.call_id == "persisted-call"


def test_budget_limit_failures_do_not_consume_capacity(tmp_path):
    config = _configuration(max_model_calls=1, max_model_calls_per_role=1)
    controller = _controller(tmp_path, config)
    with pytest.raises(ValueError):
        controller.budgets.admit_model_call(
            "unknown-role",
            input_tokens_reserved=1,
            output_tokens_reserved=1,
        )
    assert controller.budgets.snapshot.model_calls == 0
    controller.budgets.admit_model_call(
        "tested-model",
        input_tokens_reserved=1,
        output_tokens_reserved=1,
        call_id="first",
    )
    with pytest.raises(BudgetExceeded):
        controller.budgets.admit_model_call(
            "defender-1",
            input_tokens_reserved=1,
            output_tokens_reserved=1,
        )
    assert controller.budgets.snapshot.model_calls == 1


def test_run_elapsed_cap_is_recorded_before_exhaustion_is_raised(tmp_path):
    config = _configuration()
    controller = _controller(tmp_path, config)
    controller.budgets.record_run_elapsed(3.0)
    with pytest.raises(BudgetExceeded, match="run_seconds"):
        controller.budgets.record_run_elapsed(10.1)
    assert controller.budgets.snapshot.elapsed_seconds == 10.1
    with pytest.raises(ValueError, match="must not move backwards"):
        controller.budgets.record_run_elapsed(8.0)
