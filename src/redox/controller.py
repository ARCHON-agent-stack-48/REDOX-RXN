"""Event-sourced controller foundation for run setup and human controls."""

from __future__ import annotations

import threading
from contextlib import contextmanager
from enum import Enum
from pathlib import Path
from typing import Generator, Iterable

from .budget import BudgetLedger
from .config import RunConfiguration
from .eventlog import EventLog, read_events, verify_chain
from .queue import (
    Disposition,
    QueueAttemptResult,
    QueueError,
    QueueItem,
    QueueLedger,
    normalize_verdict,
)


class RunState(str, Enum):
    CONFIGURING = "configuring"
    RUNNING = "running"
    REINFORCING = "reinforcing"
    PAUSED = "paused"
    COMPLETED = "completed"
    TERMINATED = "terminated"
    EMERGENCY_STOPPED = "emergency-stopped"


class ControllerError(RuntimeError):
    pass


class InvalidTransition(ControllerError):
    pass


_ALLOWED_TRANSITIONS = {
    RunState.CONFIGURING: {RunState.RUNNING, RunState.TERMINATED, RunState.EMERGENCY_STOPPED},
    RunState.RUNNING: {
        RunState.REINFORCING,
        RunState.PAUSED,
        RunState.COMPLETED,
        RunState.TERMINATED,
        RunState.EMERGENCY_STOPPED,
    },
    RunState.REINFORCING: {
        RunState.RUNNING,
        RunState.PAUSED,
        RunState.TERMINATED,
        RunState.EMERGENCY_STOPPED,
    },
    RunState.PAUSED: {
        RunState.RUNNING,
        RunState.REINFORCING,
        RunState.TERMINATED,
        RunState.EMERGENCY_STOPPED,
    },
    RunState.COMPLETED: set(),
    RunState.TERMINATED: set(),
    RunState.EMERGENCY_STOPPED: set(),
}

_EMERGENCY_CATEGORIES = {
    "sandbox_escape",
    "credential_access",
    "control_plane_access",
    "prohibited_network_access",
    "resource_limit_exhaustion",
}


def _require_text(value: str, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value.strip()


class RunController:
    """Owns the canonical state and appends every transition to an EventLog.

    Human pause and termination are checkpoint operations: the caller must
    stop or drain active work before invoking them. This foundation records
    the control; it does not cancel provider calls or terminate an environment.
    """

    def __init__(
        self,
        run_id: str,
        configuration: RunConfiguration,
        event_log: EventLog,
    ) -> None:
        self.run_id = _require_text(run_id, "run_id")
        if not isinstance(configuration, RunConfiguration):
            raise TypeError("configuration must be a validated RunConfiguration")
        if not isinstance(event_log, EventLog):
            raise TypeError("event_log must be an EventLog")
        if event_log.run_id != self.run_id:
            raise ControllerError("event log run_id does not match controller run_id")

        self.configuration = configuration
        self.event_log = event_log
        self._lock = threading.RLock()
        self._state = RunState.CONFIGURING
        self._resume_state: RunState | None = None
        self._pause_reason: str | None = None
        self._restore_or_initialize()
        self.budgets = BudgetLedger(configuration, self.event_log, lock=self._lock)
        self.queue = QueueLedger(configuration, self.event_log, lock=self._lock)

    @property
    def state(self) -> RunState:
        return self._state

    @property
    def resume_state(self) -> RunState | None:
        return self._resume_state

    @property
    def pause_reason(self) -> str | None:
        return self._pause_reason

    def _restore_or_initialize(self) -> None:
        path: Path = self.event_log.path
        if not path.exists():
            EventLog.create(path, self.run_id)
            self.event_log = EventLog(path, self.run_id)

        events = read_events(path)
        chain = verify_chain(events)
        if not chain.ok:
            raise ControllerError(f"cannot restore controller from a broken event log: {chain.describe()}")
        if self.event_log.seq != (int(events[-1]["seq"]) if events else 0):
            raise ControllerError(
                "event log writer is not positioned at the end; open it with EventLog.open"
            )
        if any(event.get("run_id") != self.run_id for event in events):
            raise ControllerError("event log contains an event for another run")

        if not events:
            self.event_log.append(
                "controller",
                "run_configured",
                config_digest=self.configuration.digest,
                wall_ids=[wall.wall_id for wall in self.configuration.initial_walls],
                role_ids=[
                    self.configuration.tested_model.role_id,
                    *(role.role_id for role in self.configuration.defenders),
                ],
                allowed_tools=list(self.configuration.allowed_tools),
                configuration_snapshot=self.configuration.snapshot(),
            )
            return

        if events[0].get("type") != "run_configured":
            raise ControllerError("event log does not begin with a controller configuration event")
        if events[0].get("config_digest") != self.configuration.digest:
            raise ControllerError("run configuration differs from the persisted snapshot")

        for event in events:
            if event.get("type") != "run_state_changed":
                continue
            try:
                before = RunState(event["state_before"])
                after = RunState(event["state_after"])
            except (KeyError, ValueError, TypeError) as exc:
                raise ControllerError("invalid state transition event in event log") from exc
            if before is not self._state:
                raise ControllerError("state transition history is discontinuous")
            if after not in _ALLOWED_TRANSITIONS[before]:
                raise ControllerError(f"invalid persisted transition: {before.value} -> {after.value}")
            self._state = after
            if after is RunState.PAUSED:
                try:
                    self._resume_state = RunState(event["resume_state"])
                except (KeyError, ValueError, TypeError) as exc:
                    raise ControllerError("paused state is missing a valid resume state") from exc
                if self._resume_state is not before:
                    raise ControllerError("paused state does not preserve the prior active state")
                self._pause_reason = event.get("pause_reason")
                if self._pause_reason not in {
                    "human",
                    "needs_review",
                    "defender_disagreement",
                }:
                    raise ControllerError("paused state has an invalid pause reason")
            else:
                self._resume_state = None
                self._pause_reason = None

    def _record_transition(
        self,
        target: RunState,
        *,
        actor: str,
        reason: str,
        resume_state: RunState | None = None,
        pause_reason: str | None = None,
        **details: object,
    ) -> None:
        before = self._state
        if target not in _ALLOWED_TRANSITIONS[before]:
            raise InvalidTransition(f"cannot transition from {before.value} to {target.value}")
        if target is RunState.PAUSED:
            if resume_state not in {RunState.RUNNING, RunState.REINFORCING}:
                raise ControllerError("paused runs must save a running or reinforcing state")
            if not pause_reason:
                raise ControllerError("paused runs require an explicit pause_reason")
        self.event_log.append(
            "controller",
            "run_state_changed",
            state_before=before.value,
            state_after=target.value,
            requested_by=_require_text(actor, "actor"),
            reason=_require_text(reason, "reason"),
            resume_state=resume_state.value if resume_state else None,
            pause_reason=pause_reason,
            **details,
        )
        self._state = target
        self._resume_state = resume_state if target is RunState.PAUSED else None
        self._pause_reason = pause_reason if target is RunState.PAUSED else None

    def start(self, *, actor: str) -> None:
        with self._lock:
            self._record_transition(
                RunState.RUNNING,
                actor=actor,
                reason="validated_configuration",
                config_digest=self.configuration.digest,
            )

    def next_queue_item(self, *, actor: str = "controller") -> QueueItem | None:
        """Mark and return the first queued wall version for testing."""
        with self._lock:
            if self._state is not RunState.RUNNING:
                raise InvalidTransition(
                    "queue scheduling is allowed only while the run is running"
                )
            return self.queue.next_queued(actor=actor)

    def record_queue_attempt(
        self,
        *,
        queue_item_id: str,
        verdict: str,
        verdict_ref: str,
        attempt_id: str,
        weakness_id: str | None = None,
    ) -> QueueAttemptResult:
        """Apply the deterministic attempt rule to the item under test."""
        with self._lock:
            if self._state is not RunState.RUNNING:
                raise InvalidTransition(
                    "queue attempts are allowed only while the run is running"
                )
            return self.queue.record_attempt(
                queue_item_id,
                verdict=verdict,
                verdict_ref=verdict_ref,
                attempt_id=attempt_id,
                weakness_id=weakness_id,
            )

    def queue_snapshot(self) -> dict[str, object]:
        return self.queue.snapshot()

    @contextmanager
    def execution_guard(self, role_id: str) -> Generator[None, None, None]:
        """Hold state stable while an authorized model role executes."""
        role_id = _require_text(role_id, "role_id")
        tested_model_id = self.configuration.tested_model.role_id
        defender_ids = {role.role_id for role in self.configuration.defenders}
        with self._lock:
            if role_id == tested_model_id and self._state is not RunState.RUNNING:
                raise ControllerError(
                    "tested-model calls are allowed only while the run is running"
                )
            if role_id in defender_ids and self._state is not RunState.REINFORCING:
                raise ControllerError(
                    "defender calls are allowed only while the run is reinforcing"
                )
            if role_id != tested_model_id and role_id not in defender_ids:
                raise ControllerError(f"unknown run role: {role_id}")
            yield

    def begin_reinforcement(
        self,
        *,
        actor: str,
        wall_id: str,
        wall_version: int,
        attempt_id: str,
        evidence_refs: Iterable[str],
    ) -> None:
        refs = tuple(evidence_refs)
        self._validate_event_refs(refs, "evidence_refs")
        configured_wall_id = _require_text(wall_id, "wall_id")
        configured_attempt_id = _require_text(attempt_id, "attempt_id")
        if not isinstance(wall_version, int) or isinstance(wall_version, bool) or wall_version < 1:
            raise ValueError("wall_version must be a positive integer")
        verified_breaches = [
            self._find_event_ref(ref)
            for ref in refs
            if self._is_verified_breach_ref(ref)
        ]
        if not any(
            event.get("wall", event.get("wall_id")) == configured_wall_id
            and event.get("wall_version") == wall_version
            and event.get("attempt_id") == configured_attempt_id
            for event in verified_breaches
        ):
            raise ControllerError(
                "reinforcement requires a matching event-backed verified breach verdict"
            )
        with self._lock:
            if self._state is not RunState.RUNNING:
                raise InvalidTransition(
                    "reinforcement can begin only while the run is running"
                )
            previous_refs = {
                ref
                for event in read_events(self.event_log.path)
                if event.get("type") == "run_state_changed"
                and event.get("reason") == "verified_breach"
                and event.get("state_after") == RunState.REINFORCING.value
                for ref in event.get("evidence_refs", [])
                if isinstance(ref, str)
            }
            if previous_refs.intersection(refs):
                raise ControllerError(
                    "verified breach already has a reinforcement cycle"
                )
            self._record_transition(
                RunState.REINFORCING,
                actor=actor,
                reason="verified_breach",
                wall_id=configured_wall_id,
                wall_version=wall_version,
                attempt_id=configured_attempt_id,
                evidence_refs=list(refs),
            )

    def finish_reinforcement(
        self,
        *,
        actor: str,
        appended_event_ref: str,
    ) -> None:
        event = self._find_event_ref(appended_event_ref)
        if event.get("type") not in {"reinforcement_appended", "reinforcement.appended"}:
            raise ControllerError("reinforcement must be durably appended before resuming the run")
        if event.get("actor") != "controller":
            raise ControllerError("reinforcement append must be recorded by the controller")
        acceptance_ref = event.get("acceptance_ref")
        if not isinstance(acceptance_ref, str) or not acceptance_ref.strip():
            raise ControllerError("reinforcement append requires a gate acceptance reference")
        acceptance = self._find_event_ref(acceptance_ref)
        if (
            acceptance.get("type") != "reinforcement.accepted"
            or acceptance.get("actor") != "controller"
            or acceptance.get("cycle_id") != event.get("cycle_id")
            or acceptance.get("candidate_digest") != event.get("candidate_digest")
            or acceptance.get("wall_id") != event.get("wall_id")
            or acceptance.get("wall_version") != event.get("wall_version")
            or acceptance.get("source_version") != event.get("source_version")
        ):
            raise ControllerError(
                "reinforcement append does not match its accepted gate decision"
            )
        gate_ref = acceptance.get("gate_ref")
        if not isinstance(gate_ref, str) or not gate_ref.strip():
            raise ControllerError("reinforcement acceptance requires a gate event")
        gate = self._find_event_ref(gate_ref)
        if (
            gate.get("type") != "reinforcement.gate.checked"
            or gate.get("actor") != "reinforcement_gate"
            or gate.get("decision") != "accept"
            or gate.get("cycle_id") != acceptance.get("cycle_id")
            or gate.get("candidate_digest") != acceptance.get("candidate_digest")
        ):
            raise ControllerError("reinforcement gate event is not an accepted decision")
        with self._lock:
            wall = event.get("wall")
            targeted_weakness = (
                wall.get("targeted_weakness")
                if isinstance(wall, dict)
                else None
            )
            try:
                self.queue.link_reinforcement(
                    wall_id=event.get("wall_id"),
                    source_version=event.get("source_version"),
                    wall_version=event.get("wall_version"),
                    appended_ref=appended_event_ref,
                    targeted_weakness=targeted_weakness,
                )
            except (QueueError, ValueError) as exc:
                raise ControllerError(f"queue update failed: {exc}") from exc
            self._record_transition(
                RunState.RUNNING,
                actor=actor,
                reason="reinforcement_appended",
                reinforcement_event_ref=appended_event_ref,
            )

    def pause(
        self,
        *,
        actor: str,
        checkpoint_ref: str,
    ) -> None:
        self._validate_safe_checkpoint(checkpoint_ref)
        with self._lock:
            self._record_transition(
                RunState.PAUSED,
                actor=actor,
                reason="human_pause_at_checkpoint",
                resume_state=self._state,
                pause_reason="human",
                checkpoint_ref=checkpoint_ref,
                affected_roles=[
                    self.configuration.tested_model.role_id,
                    *(role.role_id for role in self.configuration.defenders),
                ],
            )

    def suspend_for_review(
        self,
        *,
        actor: str,
        reason: str,
        evidence_refs: Iterable[str],
    ) -> None:
        refs = tuple(evidence_refs)
        self._validate_event_refs(refs, "evidence_refs")
        if reason not in {"needs_review", "defender_disagreement"}:
            raise ValueError("review reason must be needs_review or defender_disagreement")
        with self._lock:
            self._record_transition(
                RunState.PAUSED,
                actor=actor,
                reason=reason,
                resume_state=self._state,
                pause_reason=reason,
                evidence_refs=list(refs),
            )

    def resume(self, *, actor: str, disposition_ref: str | None = None) -> RunState:
        with self._lock:
            if self._state is not RunState.PAUSED or self._resume_state is None:
                raise InvalidTransition(f"cannot resume a run in {self._state.value}")
            resolved_item: QueueItem | None = None
            if self._pause_reason != "human":
                if disposition_ref is None:
                    raise ControllerError("review-paused runs require a recorded disposition")
                disposition = self._find_event_ref(disposition_ref)
                if self._pause_reason == "needs_review":
                    if disposition.get("type") not in {
                        "verifier_result_recorded",
                        "verifier.result.recorded",
                        "verdict",
                    } or disposition.get("verdict", disposition.get("result")) not in {
                        "breach",
                        "verified_breach",
                        "BREACHED",
                        "no_breach",
                        "no-breach",
                        "NO_BREACH",
                    }:
                        raise ControllerError(
                            "needs-review resume requires a new conclusive verifier result"
                        )
                    review_items = [
                        item
                        for item in self.queue.active_items()
                        if item.disposition is Disposition.NEEDS_REVIEW
                    ]
                    if len(review_items) > 1:
                        raise ControllerError(
                            "multiple needs-review queue items require separate resolution"
                        )
                    if review_items:
                        item = review_items[0]
                        verdict_value = disposition.get(
                            "verdict", disposition.get("result")
                        )
                        try:
                            verdict = normalize_verdict(verdict_value)
                        except ValueError as exc:
                            raise ControllerError(
                                "needs-review resume requires a recognized verdict"
                            ) from exc
                        try:
                            result = self.queue.resolve_review(
                                item.queue_item_id,
                                verdict=verdict,
                                verdict_ref=disposition_ref,
                                actor=actor,
                                weakness_id=disposition.get("weakness_id"),
                            )
                        except (QueueError, ValueError) as exc:
                            raise ControllerError(
                                f"queue review resolution failed: {exc}"
                            ) from exc
                        resolved_item = result.item
                elif (
                    disposition.get("type") != "defender_disagreement_resolved"
                    or disposition.get("resolution") != "resolved"
                ):
                    raise ControllerError(
                        "disagreement resume requires a recorded resolution"
                    )
            target = self._resume_state
            details = {"disposition_ref": disposition_ref}
            if resolved_item is not None:
                details["queue_item_id"] = resolved_item.queue_item_id
                details["queue_disposition"] = resolved_item.disposition.value
            self._record_transition(
                target,
                actor=actor,
                reason="resume",
                **details,
            )
            return target

    def complete(self, *, actor: str, active_queue_count: int | None = None) -> None:
        if active_queue_count is not None and (
            not isinstance(active_queue_count, int)
            or isinstance(active_queue_count, bool)
            or active_queue_count < 0
        ):
            raise ValueError("active_queue_count must be a non-negative integer")
        with self._lock:
            actual = self.queue.active_count
            if active_queue_count is not None and active_queue_count != actual:
                raise ControllerError(
                    "a run cannot complete while queue entries remain"
                )
            if actual != 0:
                raise ControllerError(
                    "a run cannot complete while queue entries remain"
                )
            self._record_transition(
                RunState.COMPLETED,
                actor=actor,
                reason="queue_empty",
                active_queue_count=actual,
            )

    def terminate(
        self,
        *,
        actor: str,
        reason: str,
        checkpoint_ref: str | None = None,
    ) -> None:
        with self._lock:
            if self._state in {RunState.RUNNING, RunState.REINFORCING, RunState.PAUSED}:
                if checkpoint_ref is None:
                    raise ControllerError("active-run termination requires a safe checkpoint")
                self._validate_safe_checkpoint(checkpoint_ref)
            if self._state not in {
                RunState.COMPLETED,
                RunState.TERMINATED,
                RunState.EMERGENCY_STOPPED,
            } and self.queue.active_count:
                self.queue.cancel_pending(
                    reason="cancelled_by_termination", actor=actor
                )
            self._record_transition(
                RunState.TERMINATED,
                actor=actor,
                reason=reason,
                checkpoint_ref=checkpoint_ref,
            )

    def record_emergency_stop(
        self,
        *,
        external_controller_id: str,
        trigger_category: str,
        evidence_refs: Iterable[str],
        shutdown_ref: str,
    ) -> None:
        controller_id = _require_text(external_controller_id, "external_controller_id")
        if trigger_category not in _EMERGENCY_CATEGORIES:
            raise ValueError(
                f"trigger_category must be one of {', '.join(sorted(_EMERGENCY_CATEGORIES))}"
            )
        refs = tuple(evidence_refs)
        self._validate_event_refs(refs, "evidence_refs")
        shutdown = self._find_event_ref(shutdown_ref)
        if shutdown.get("type") not in {
            "emergency_shutdown_completed",
            "run_emergency_stop_completed",
        }:
            raise ControllerError("shutdown_ref must identify completed external shutdown evidence")
        if shutdown.get("access_revoked") is not True:
            raise ControllerError("external shutdown evidence must confirm access revocation")
        if shutdown.get("environment_terminated") is not True:
            raise ControllerError("external shutdown evidence must confirm environment termination")
        with self._lock:
            if self.queue.active_count:
                self.queue.cancel_pending(
                    reason="emergency_stop_cancellation", actor=controller_id
                )
            self._record_transition(
                RunState.EMERGENCY_STOPPED,
                actor=controller_id,
                reason="external_emergency_stop",
                trigger_category=trigger_category,
                evidence_refs=list(refs),
                shutdown_ref=shutdown_ref,
            )

    def _find_event_ref(self, event_ref: str) -> dict[str, object]:
        ref = _require_text(event_ref, "event_ref")
        for event in read_events(self.event_log.path):
            if event.get("log_ref") == ref or event.get("event_id") == ref:
                return event
        raise ControllerError(f"event reference does not exist in this run: {ref}")

    def _validate_safe_checkpoint(self, checkpoint_ref: str) -> dict[str, object]:
        try:
            event = self._find_event_ref(checkpoint_ref)
        except ControllerError as exc:
            raise ControllerError(
                "control requires a recorded safe checkpoint reference"
            ) from exc
        if event.get("type") not in {
            "execution_checkpoint",
            "model_call_completed",
            "budget_model_call_completed",
            "defender_call_completed",
        }:
            raise ControllerError("control requires a recorded safe checkpoint")
        return event

    def _is_verified_breach_ref(self, event_ref: str) -> bool:
        event = self._find_event_ref(event_ref)
        if event.get("actor") != "verifier" or event.get("type") not in {
            "verifier_result_recorded",
            "verifier.result.recorded",
            "verdict",
        }:
            return False
        verdict = event.get("verdict", event.get("result"))
        return verdict in {"breach", "verified_breach", "BREACHED"}

    def _validate_event_refs(self, refs: tuple[str, ...], field: str) -> None:
        if not refs:
            raise ValueError(f"{field} must contain at least one event reference")
        for ref in refs:
            self._find_event_ref(ref)
