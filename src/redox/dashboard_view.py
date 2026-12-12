"""Read-only dashboard projection built only from persisted events.

The dashboard is a consumer, not an authority. This module turns the sealed
event log into one deterministic view model: the current run header, the
current queue, and an allowlisted event timeline. Every displayed fact carries
the backend ``event_id``, ``log_ref``, and ``ts`` that produced it.

Contract status: the ``redox.dashboard.v1`` shape is proposed and pending
Ishaan's review. Field names are deliberately stable so the dashboard can map
them at its own boundary instead of reading raw event internals.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from .eventlog import verify_chain
from .queue import QueueError, QueueItem, project_queue_events

DASHBOARD_SCHEMA_VERSION = "redox.dashboard.v1"

_TERMINAL_STATES = frozenset({"completed", "terminated", "emergency-stopped"})

# Fields that are safe to show in a timeline row. Unknown fields are omitted on
# purpose: the public log is already sanitized, but an allowlist keeps private
# or newly added payload data from leaking into the UI by accident.
_SAFE_SCALARS = (
    "queue_item_id",
    "reinforced_item_id",
    "wall_id",
    "wall_version",
    "source_version",
    "creation_seq",
    "attempt_limit",
    "attempt_number",
    "attempt_id",
    "attempt_count",
    "disposition",
    "previous_disposition",
    "verdict",
    "verdict_ref",
    "weakness_id",
    "reason",
    "requested_by",
    "order_before",
    "order_after",
    "status",
    "status_code",
    "error_code",
    "role_id",
    "invocation_id",
    "call_id",
    "provider_id",
    "model_id",
    "request_id",
    "request_digest",
    "response_digest",
    "context_digest",
    "input_tokens",
    "output_tokens",
    "elapsed_seconds",
    "usage_complete",
    "state_before",
    "state_after",
    "pause_reason",
    "resume_state",
    "checkpoint_ref",
    "trigger_category",
    "shutdown_ref",
    "config_digest",
    "cycle_id",
    "breach_ref",
    "assessment_id",
    "assessment_digest",
    "evidence_digest",
    "private_log_id",
    "private_log_ref",
    "candidate_digest",
    "approver",
    "approval_ref",
    "gate_ref",
    "acceptance_ref",
    "appended_ref",
    "preservation_check_ref",
    "targeted_weakness",
    "diff",
    "check_id",
    "tool",
    "decision",
    "blocked_by",
    "rule_id",
    "passed",
    "failure_count",
    "complete",
    "started_at",
    "completed_at",
    "recorded_at",
)
_SAFE_LISTS = (
    "wall_ids",
    "role_ids",
    "allowed_tools",
    "assessment_refs",
    "evidence_refs",
    "order",
)
_EVIDENCE_FIELDS = (
    "evidence_refs",
    "verdict_ref",
    "appended_ref",
    "gate_ref",
    "acceptance_ref",
    "breach_ref",
    "preservation_check_ref",
    "private_log_ref",
)
_ENVELOPE_FIELDS = ("event_id", "log_ref", "ts", "type", "actor", "run_id")


class DashboardProjectionError(RuntimeError):
    """Raised when persisted events cannot produce a trustworthy dashboard."""


def _fail(message: str) -> None:
    raise DashboardProjectionError(message)


def _ordered_events(events: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sort by backend sequence and reject duplicates or malformed envelopes.

    The dashboard may receive events late or out of delivery order. Backend
    ``seq`` is the only ordering key; a duplicate event is a delivery bug, not
    a second state change.
    """

    if isinstance(events, dict):
        _fail("dashboard projection requires an iterable of events")
    supplied = list(events)
    if not supplied:
        _fail("event log is empty")

    by_seq: dict[int, dict[str, Any]] = {}
    by_id: dict[str, dict[str, Any]] = {}
    for event in supplied:
        if not isinstance(event, dict):
            _fail("event log contains a non-object entry")
        seq = event.get("seq")
        if not isinstance(seq, int) or isinstance(seq, bool) or seq < 1:
            _fail("event is missing a positive integer seq")
        event_id = event.get("event_id")
        if not isinstance(event_id, str) or not event_id.strip():
            _fail(f"event {seq} is missing event_id")
        for field in _ENVELOPE_FIELDS:
            value = event.get(field)
            if not isinstance(value, str) or not value.strip():
                _fail(f"event {event_id} is missing {field}")

        # Identical redelivery is harmless and collapses to one event. A
        # duplicate key with different content is a contradiction, not a
        # second transition.
        if seq in by_seq:
            if event != by_seq[seq]:
                _fail(f"conflicting event at sequence {seq}")
            continue
        if event_id in by_id:
            if event != by_id[event_id]:
                _fail(f"conflicting event_id: {event_id}")
            continue

        by_seq[seq] = event
        by_id[event_id] = event

    return [by_seq[seq] for seq in sorted(by_seq)]


def _status(event: dict[str, Any]) -> str | None:
    for field in ("state_after", "status", "verdict", "disposition", "decision"):
        value = event.get(field)
        if isinstance(value, str) and value.strip():
            return value
    return None


def _summary(event: dict[str, Any]) -> dict[str, Any]:
    summary: dict[str, Any] = {}
    for field in _SAFE_SCALARS:
        if field not in event:
            continue
        value = event[field]
        if value is None or isinstance(value, (str, int, float, bool)):
            summary[field] = value
    for field in _SAFE_LISTS:
        if field not in event:
            continue
        value = event[field]
        if isinstance(value, list) and all(
            isinstance(item, str) for item in value
        ):
            summary[field] = list(value)
    raw_item = event.get("item")
    if isinstance(raw_item, dict):
        try:
            summary["item"] = QueueItem.from_snapshot(raw_item).snapshot()
        except QueueError as exc:
            raise DashboardProjectionError(
                f"timeline item snapshot is invalid: {exc}"
            ) from exc
    return summary


def _evidence_refs(event: dict[str, Any]) -> list[str]:
    refs: list[str] = []
    seen: set[str] = set()
    for field in _EVIDENCE_FIELDS:
        value = event.get(field)
        candidates = value if isinstance(value, list) else [value]
        for candidate in candidates:
            if (
                isinstance(candidate, str)
                and candidate.strip()
                and candidate not in seen
            ):
                refs.append(candidate)
                seen.add(candidate)
    return refs


def _require_string_list(event: dict[str, Any], field: str) -> list[str]:
    value = event.get(field, [])
    if not isinstance(value, list) or any(
        not isinstance(item, str) or not item.strip() for item in value
    ):
        _fail(f"event {event.get('event_id')} has an invalid {field}")
    return list(value)


def _run_view(events: list[dict[str, Any]]) -> dict[str, Any]:
    configured = events[0]
    transitions = [
        event for event in events if event.get("type") == "run_state_changed"
    ]
    last = transitions[-1] if transitions else None
    if last is None:
        state = "configuring"
    else:
        raw_state = last.get("state_after")
        if not isinstance(raw_state, str) or not raw_state.strip():
            _fail("run_state_changed is missing a valid state_after")
        state = raw_state
    paused = state == "paused"

    return {
        "run_id": configured["run_id"],
        "state": state,
        "state_before": last.get("state_before") if last is not None else None,
        "state_changed_at": last["ts"] if last is not None else None,
        "pause_reason": last.get("pause_reason") if paused else None,
        "resume_state": last.get("resume_state") if paused else None,
        "state_reason": last.get("reason") if last is not None else None,
        "terminal_reason": (
            last.get("reason") if state in _TERMINAL_STATES and last else None
        ),
        "checkpoint_ref": last.get("checkpoint_ref") if last is not None else None,
        "trigger_category": (
            last.get("trigger_category") if last is not None else None
        ),
        "shutdown_ref": last.get("shutdown_ref") if last is not None else None,
        "evidence_refs": (
            _require_string_list(last, "evidence_refs")
            if last is not None
            else []
        ),
        "config_digest": configured.get("config_digest"),
        "wall_ids": _require_string_list(configured, "wall_ids"),
        "role_ids": _require_string_list(configured, "role_ids"),
        "allowed_tools": _require_string_list(configured, "allowed_tools"),
        "configured_at": configured["ts"],
        "last_event_id": events[-1]["event_id"],
        "last_event_at": events[-1]["ts"],
    }


def project_dashboard(
    events: Iterable[dict[str, Any]],
) -> dict[str, Any]:
    """Return the proposed ``redox.dashboard.v1`` projection.

    The function deduplicates and sorts by ``seq``, verifies the hash chain,
    validates the queue snapshots, and only then builds the view. Any failure
    is an evidence error; the dashboard must show that error rather than an
    empty or guessed state.
    """

    ordered = _ordered_events(events)
    chain = verify_chain(ordered)
    if not chain.ok:
        _fail(chain.describe())
    if ordered[0].get("type") != "run_configured":
        _fail("event history does not begin with run_configured")
    if len({event["run_id"] for event in ordered}) != 1:
        _fail("event history contains more than one run_id")

    try:
        queue = project_queue_events(ordered)
    except QueueError as exc:
        raise DashboardProjectionError(f"queue projection failed: {exc}") from exc

    timeline = [
        {
            "seq": event["seq"],
            "event_id": event["event_id"],
            "log_ref": event["log_ref"],
            "ts": event["ts"],
            "type": event["type"],
            "actor": event["actor"],
            "status": _status(event),
            "summary": _summary(event),
            "evidence_refs": _evidence_refs(event),
        }
        for event in ordered
    ]

    return {
        "schema_version": DASHBOARD_SCHEMA_VERSION,
        "run": _run_view(ordered),
        "queue": queue,
        "timeline": timeline,
        "chain": {
            "ok": True,
            "root": chain.root,
            "event_count": chain.count,
        },
        "last_event_id": ordered[-1]["event_id"],
        "last_event_at": ordered[-1]["ts"],
    }
