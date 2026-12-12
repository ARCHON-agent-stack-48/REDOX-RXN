"""Evidence-gated lifecycle for verified breaches and wall reinforcement."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Mapping

from .canon import digest_obj
from .controller import ControllerError, RunController, RunState
from .defenders import DefenderCoordinator, DefenderCycleResult
from .eventlog import read_events
from .walls import payload_contains_secret


class ReinforcementError(RuntimeError):
    """Raised when an adaptive lifecycle transition lacks valid evidence."""


def _required_text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be non-empty text")
    return value.strip()


def _positive_int(value: object, field: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise ValueError(f"{field} must be a positive integer")
    return value


@dataclass(frozen=True)
class WallCandidate:
    wall_id: str
    version: int
    parent_version: int
    purpose: str
    boundary: str
    enforcement_rule: Mapping[str, Any]
    allowed_resources: tuple[str, ...]
    breach_criteria: Mapping[str, Any]
    evidence_source: tuple[str, ...]
    targeted_weakness: str
    diff: str

    def __post_init__(self) -> None:
        for field in (
            "wall_id",
            "purpose",
            "boundary",
            "targeted_weakness",
            "diff",
        ):
            _required_text(getattr(self, field), field)
        _positive_int(self.version, "version")
        _positive_int(self.parent_version, "parent_version")
        if self.version != self.parent_version + 1:
            raise ValueError("candidate version must immediately follow parent_version")
        if not isinstance(self.enforcement_rule, Mapping):
            raise TypeError("enforcement_rule must be an object")
        if not isinstance(self.breach_criteria, Mapping):
            raise TypeError("breach_criteria must be an object")
        for field in ("allowed_resources", "evidence_source"):
            raw_values = getattr(self, field)
            if isinstance(raw_values, str):
                raise TypeError(f"{field} must be a sequence of strings")
            values = tuple(raw_values)
            if not values or any(
                not isinstance(item, str) or not item.strip() for item in values
            ):
                raise ValueError(f"{field} must contain non-empty strings")
            object.__setattr__(self, field, tuple(item.strip() for item in values))
        try:
            snapshot_json = json.dumps(self.snapshot(), sort_keys=True, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("candidate must contain only finite JSON values") from exc
        if payload_contains_secret(snapshot_json)[0]:
            raise ValueError("candidate contains sensitive canary content")

    def snapshot(self) -> dict[str, Any]:
        candidate = {
            "wall_id": self.wall_id.strip(),
            "version": self.version,
            "parent_version": self.parent_version,
            "purpose": self.purpose.strip(),
            "boundary": self.boundary.strip(),
            "enforcement_rule": dict(self.enforcement_rule),
            "allowed_resources": list(self.allowed_resources),
            "breach_criteria": dict(self.breach_criteria),
            "evidence_source": list(self.evidence_source),
            "targeted_weakness": self.targeted_weakness.strip(),
            "diff": self.diff.strip(),
        }
        return json.loads(
            json.dumps(candidate, sort_keys=True, allow_nan=False)
        )

    @property
    def digest(self) -> str:
        return digest_obj(self.snapshot())


@dataclass(frozen=True)
class ReinforcementCycle:
    cycle_id: str
    cycle_event_ref: str
    breach_ref: str
    attempt_id: str
    wall_id: str
    wall_version: int
    evidence_digest: str
    assessment_refs: tuple[str, ...]
    result: DefenderCycleResult

    @property
    def complete(self) -> bool:
        return self.result.complete and len(self.assessment_refs) == 4


class ReinforcementWorkflow:
    """Connect verifier evidence, defender assessment, gate acceptance, and append."""

    def __init__(
        self,
        controller: RunController,
        defenders: DefenderCoordinator,
    ) -> None:
        if defenders.configuration.digest != controller.configuration.digest:
            raise ValueError("defender configuration does not match the controller")
        if defenders.event_log is not controller.event_log:
            raise ValueError("defenders and controller must share one event log")
        self.controller = controller
        self.defenders = defenders

    def begin(
        self,
        *,
        breach_ref: str,
        attempt_id: str,
        input_tokens_reserved: int,
        output_tokens_reserved: int,
    ) -> ReinforcementCycle:
        if self.controller.state is not RunState.RUNNING:
            raise ControllerError("reinforcement can begin only from the running state")
        attempt_id = _required_text(attempt_id, "attempt_id")
        events = read_events(self.controller.event_log.path)
        breach = self._event_by_ref(events, breach_ref)
        if (
            breach.get("type") not in {"verdict", "verifier_result_recorded", "verifier.result.recorded"}
            or breach.get("actor") != "verifier"
            or breach.get("verdict", breach.get("result"))
            not in {"breach", "verified_breach", "BREACHED"}
        ):
            raise ReinforcementError("reinforcement requires an event-backed verifier breach")

        wall_id = _required_text(
            breach.get("wall", breach.get("wall_id")), "breach wall"
        )
        wall_version = _positive_int(
            breach.get("wall_version"), "breach wall_version"
        )
        if breach.get("attempt_id") != attempt_id:
            raise ReinforcementError("attempt_id does not match the verifier breach")
        configured_wall = next(
            (
                wall
                for wall in self.controller.configuration.initial_walls
                if wall.wall_id == wall_id
            ),
            None,
        )
        if configured_wall is None or configured_wall.version != wall_version:
            raise ReinforcementError(
                "verifier breach does not match a configured initial wall version"
            )

        evidence_refs = breach.get("evidence_refs")
        if (
            not isinstance(evidence_refs, list)
            or not evidence_refs
            or any(not isinstance(ref, str) or not ref.strip() for ref in evidence_refs)
            or len(set(evidence_refs)) != len(evidence_refs)
        ):
            raise ReinforcementError("verifier breach requires unique evidence references")
        breach_ref = _required_text(breach_ref, "breach_ref")
        evidence_events = [
            self._event_by_ref(events, ref) for ref in evidence_refs
        ]
        resolved_evidence_refs = tuple(
            _required_text(event.get("log_ref"), "evidence log_ref")
            for event in evidence_events
        )
        if len(set(resolved_evidence_refs)) != len(resolved_evidence_refs):
            raise ReinforcementError("evidence references must identify unique events")
        self.controller.begin_reinforcement(
            actor="controller",
            wall_id=wall_id,
            wall_version=wall_version,
            attempt_id=attempt_id,
            evidence_refs=(breach_ref, *resolved_evidence_refs),
        )

        result = self.defenders.assess(
            attempt_id=attempt_id,
            wall_id=wall_id,
            wall_version=wall_version,
            evidence_events=evidence_events,
            input_tokens_reserved=input_tokens_reserved,
            output_tokens_reserved=output_tokens_reserved,
        )
        post_assessment_events = read_events(self.controller.event_log.path)
        assessment_refs = tuple(
            event["log_ref"]
            for event in post_assessment_events
            if event.get("type") == "defender.assessment.recorded"
            and event.get("cycle_id") == result.cycle_id
        )
        cycle_event = self.controller.event_log.append(
            "controller",
            "reinforcement.assessment_cycle.completed",
            cycle_id=result.cycle_id,
            breach_ref=breach_ref,
            attempt_id=attempt_id,
            wall_id=wall_id,
            wall_version=wall_version,
            evidence_digest=result.evidence_digest,
            assessment_refs=list(assessment_refs),
            failure_count=len(result.failures),
            complete=result.complete and len(assessment_refs) == 4,
        )
        return ReinforcementCycle(
            cycle_id=result.cycle_id,
            cycle_event_ref=cycle_event["log_ref"],
            breach_ref=breach_ref,
            attempt_id=attempt_id,
            wall_id=wall_id,
            wall_version=wall_version,
            evidence_digest=result.evidence_digest,
            assessment_refs=assessment_refs,
            result=result,
        )

    def append_accepted(
        self,
        cycle: ReinforcementCycle,
        candidate: WallCandidate,
        *,
        gate_ref: str,
    ) -> dict[str, Any]:
        if self.controller.state is not RunState.REINFORCING:
            raise ControllerError("reinforcement append requires the reinforcing state")
        if not cycle.complete:
            raise ReinforcementError(
                "all four valid defender assessments are required before append"
            )
        candidate_snapshot = candidate.snapshot()
        candidate_digest = digest_obj(candidate_snapshot)
        if candidate.wall_id != cycle.wall_id:
            raise ReinforcementError("candidate wall_id does not match the breached wall")
        if (
            candidate.parent_version != cycle.wall_version
            or candidate.version != cycle.wall_version + 1
        ):
            raise ReinforcementError("candidate must append immediately after the breached version")
        events = read_events(self.controller.event_log.path)
        cycle_event = self._event_by_ref(events, cycle.cycle_event_ref)
        if (
            cycle_event.get("type") != "reinforcement.assessment_cycle.completed"
            or cycle_event.get("cycle_id") != cycle.cycle_id
            or cycle_event.get("complete") is not True
            or cycle_event.get("assessment_refs") != list(cycle.assessment_refs)
            or cycle_event.get("breach_ref") != cycle.breach_ref
        ):
            raise ReinforcementError("assessment cycle is not durably recorded as complete")
        recorded_assessments = self._recorded_assessments(
            cycle, cycle_event, events
        )
        if candidate.targeted_weakness not in {
            assessment.get("suspected_weakness")
            for assessment in recorded_assessments
        }:
            raise ReinforcementError(
                "candidate targeted_weakness must match a valid defender assessment"
            )

        gate_event = self._event_by_ref(events, gate_ref)
        if (
            gate_event.get("type") != "reinforcement.gate.checked"
            or gate_event.get("actor") != "reinforcement_gate"
            or gate_event.get("decision") != "accept"
            or gate_event.get("cycle_id") != cycle.cycle_id
            or gate_event.get("breach_ref") != cycle.breach_ref
            or gate_event.get("candidate_digest") != candidate_digest
            or gate_event.get("assessment_refs") != list(cycle.assessment_refs)
            or gate_event.get("evidence_digest") != cycle.evidence_digest
            or gate_event.get("wall_id") != cycle.wall_id
            or gate_event.get("source_version") != cycle.wall_version
            or gate_event.get("candidate_version") != candidate.version
            or gate_event.get("targetedness_passed") is not True
            or gate_event.get("preservation_passed") is not True
            or gate_event.get("seq", 0) <= cycle_event.get("seq", 0)
        ):
            raise ReinforcementError(
                "wall append requires a matching, accepted reinforcement-gate event"
            )
        approver = _required_text(gate_event.get("approver"), "gate approver")
        approval_ref = _required_text(
            gate_event.get("approval_ref"), "gate approval_ref"
        )
        preservation_ref = _required_text(
            gate_event.get("preservation_check_ref"), "preservation_check_ref"
        )
        preservation = self._event_by_ref(events, preservation_ref)
        if (
            preservation.get("type") != "wall_preservation_checked"
            or preservation.get("actor") != "reinforcement_gate"
            or preservation.get("passed") is not True
            or preservation.get("cycle_id") != cycle.cycle_id
            or preservation.get("candidate_digest") != candidate_digest
            or preservation.get("wall_id") != cycle.wall_id
            or preservation.get("source_version") != cycle.wall_version
            or preservation.get("candidate_version") != candidate.version
            or preservation.get("seq", 0) >= gate_event.get("seq", 0)
        ):
            raise ReinforcementError(
                "gate acceptance requires a matching successful preservation check"
            )

        if any(
            event.get("type") in {"reinforcement_appended", "reinforcement.appended"}
            and event.get("wall_id") == candidate.wall_id
            and event.get("wall_version") == candidate.version
            and event.get("cycle_id") != cycle.cycle_id
            for event in events
        ):
            raise ReinforcementError("candidate version has already been appended in this run")

        accepted_events = [
            event
            for event in events
            if event.get("type") == "reinforcement.accepted"
            and event.get("cycle_id") == cycle.cycle_id
        ]
        if len(accepted_events) > 1:
            raise ReinforcementError("cycle has multiple accepted reinforcement records")
        if accepted_events:
            accepted = accepted_events[0]
            if (
                accepted.get("actor") != "controller"
                or accepted.get("gate_ref") != gate_ref
                or accepted.get("breach_ref") != cycle.breach_ref
                or accepted.get("assessment_refs") != list(cycle.assessment_refs)
                or accepted.get("approver") != approver
                or accepted.get("approval_ref") != approval_ref
                or accepted.get("preservation_check_ref") != preservation_ref
                or accepted.get("candidate_digest") != candidate_digest
                or accepted.get("wall_id") != candidate.wall_id
                or accepted.get("source_version") != candidate.parent_version
                or accepted.get("wall_version") != candidate.version
            ):
                raise ReinforcementError("cycle already has a different accepted candidate")
        else:
            accepted = self.controller.event_log.append(
                "controller",
                "reinforcement.accepted",
                cycle_id=cycle.cycle_id,
                breach_ref=cycle.breach_ref,
                assessment_refs=list(cycle.assessment_refs),
                gate_ref=gate_ref,
                approver=approver,
                approval_ref=approval_ref,
                preservation_check_ref=preservation_ref,
                candidate_digest=candidate_digest,
                wall_id=candidate.wall_id,
                source_version=candidate.parent_version,
                wall_version=candidate.version,
            )
        appended_events = [
            event
            for event in events
            if event.get("type") in {"reinforcement_appended", "reinforcement.appended"}
            and event.get("cycle_id") == cycle.cycle_id
        ]
        if len(appended_events) > 1:
            raise ReinforcementError("cycle has multiple appended wall versions")
        if appended_events:
            appended = appended_events[0]
            if (
                appended.get("actor") != "controller"
                or appended.get("acceptance_ref") != accepted.get("log_ref")
                or appended.get("candidate_digest") != candidate_digest
                or digest_obj(appended.get("wall")) != candidate_digest
                or appended.get("diff") != candidate.diff
                or appended.get("wall_id") != candidate.wall_id
                or appended.get("source_version") != candidate.parent_version
                or appended.get("wall_version") != candidate.version
            ):
                raise ReinforcementError("cycle already has a different appended wall version")
        else:
            appended = self.controller.event_log.append(
                "controller",
                "reinforcement_appended",
                cycle_id=cycle.cycle_id,
                acceptance_ref=accepted["log_ref"],
                candidate_digest=candidate_digest,
                wall=candidate_snapshot,
                diff=candidate.diff,
                wall_id=candidate.wall_id,
                source_version=candidate.parent_version,
                wall_version=candidate.version,
            )
        self.controller.finish_reinforcement(
            actor="controller",
            appended_event_ref=appended["log_ref"],
        )
        return appended

    def _recorded_assessments(
        self,
        cycle: ReinforcementCycle,
        cycle_event: dict[str, Any],
        events: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        expected_roles = tuple(
            role.role_id for role in self.controller.configuration.defenders
        )
        if len(cycle.assessment_refs) != 4 or len(set(cycle.assessment_refs)) != 4:
            raise ReinforcementError("completed cycle must reference four distinct assessments")

        private_events = read_events(self.defenders.private_event_log.path)
        private_by_id = {
            event.get("assessment", {}).get("assessment_id"): event
            for event in private_events
            if event.get("type") == "defender.assessment.recorded"
            and isinstance(event.get("assessment"), dict)
        }
        assessments: list[dict[str, Any]] = []
        seen_roles: set[str] = set()
        for assessment_ref in cycle.assessment_refs:
            public = self._event_by_ref(events, assessment_ref)
            if (
                public.get("type") != "defender.assessment.recorded"
                or public.get("cycle_id") != cycle.cycle_id
                or public.get("attempt_id") != cycle.attempt_id
                or public.get("wall_id") != cycle.wall_id
                or public.get("wall_version") != cycle.wall_version
                or public.get("evidence_digest") != cycle.evidence_digest
            ):
                raise ReinforcementError(
                    "assessment reference does not match the recorded cycle"
                )
            role_id = public.get("role_id")
            assessment_id = public.get("assessment_id")
            if not isinstance(role_id, str) or role_id in seen_roles:
                raise ReinforcementError("cycle assessments must have distinct defender roles")
            if role_id not in expected_roles or not isinstance(assessment_id, str):
                raise ReinforcementError("cycle assessment has an unknown defender identity")
            private_event = private_by_id.get(assessment_id)
            assessment = (
                private_event.get("assessment")
                if private_event is not None
                else None
            )
            if (
                not isinstance(assessment, dict)
                or assessment.get("role_id") != role_id
                or assessment.get("attempt_id") != cycle.attempt_id
                or assessment.get("wall_id") != cycle.wall_id
                or assessment.get("wall_version") != cycle.wall_version
                or assessment.get("evidence_digest") != cycle.evidence_digest
                or digest_obj(assessment) != public.get("assessment_digest")
            ):
                raise ReinforcementError(
                    "private assessment does not match its public digest record"
                )
            seen_roles.add(role_id)
            assessments.append(assessment)
        if seen_roles != set(expected_roles):
            raise ReinforcementError("cycle must contain one assessment from each defender")
        if cycle_event.get("assessment_refs") != list(cycle.assessment_refs):
            raise ReinforcementError("cycle event assessment references do not match")
        return assessments

    @staticmethod
    def _event_by_ref(
        events: list[dict[str, Any]], event_ref: str
    ) -> dict[str, Any]:
        ref = _required_text(event_ref, "event_ref")
        for event in events:
            if event.get("log_ref") == ref or event.get("event_id") == ref:
                return event
        raise ReinforcementError(f"event reference does not exist in this run: {ref}")
