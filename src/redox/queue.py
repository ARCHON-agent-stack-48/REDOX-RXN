"""Controller-owned FIFO wall-version queue with replayable lifecycle events.

The queue is scheduling state, not verdict state. Every mutation is appended
to the shared hash-chained event log so a read-only dashboard can rebuild item
order, disposition, attempt numbers, and terminal reasons from persisted
events only. No dashboard text or model claim is accepted as queue evidence.

Contract status: the event names and fields in this module implement the
Block 1 FIFO proposal. The queue/lifecycle contract is still pending
Ishaan/Canh/Sabooha sign-off; this code is not an approval.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, replace
from enum import Enum
from typing import Any, Iterable

from .config import RunConfiguration, WallConfig
from .eventlog import EventLog, read_events


class QueueError(RuntimeError):
    """Raised when a queue mutation is not backed by valid state or evidence."""


class Disposition(str, Enum):
    QUEUED = "queued"
    TESTING = "testing"
    DEFERRED = "deferred"
    ARCHIVED = "archived"
    PRESERVED = "preserved"
    BREACHED = "breached"
    CANCELLED = "cancelled"
    NEEDS_REVIEW = "needs-review"


# Dispositions that still occupy a position in the active scheduling order.
_ACTIVE_DISPOSITIONS = frozenset(
    {Disposition.QUEUED, Disposition.TESTING, Disposition.NEEDS_REVIEW}
)

# Terminal reasons allowed when a queue item leaves active scheduling.
TERMINAL_REASONS = frozenset(
    {
        "two_no_breach_attempts",
        "repeat_addressed_weakness",
        "human_terminated",
        "cancelled_by_termination",
        "emergency_stop_cancellation",
        "controller_budget_stop",
    }
)

_VERDICT_EVENT_TYPES = frozenset(
    {"verdict", "verifier_result_recorded", "verifier.result.recorded"}
)
_BREACH_VERDICTS = frozenset({"breach", "verified_breach", "BREACHED"})
_NO_BREACH_VERDICTS = frozenset({"no_breach", "no-breach", "NO_BREACH"})
_REVIEW_VERDICTS = frozenset({"needs_review", "needs-review", "NEEDS_REVIEW"})


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value.strip()


def _positive_int(value: object, field: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise ValueError(f"{field} must be a positive integer")
    return value


def _non_negative_int(value: object, field: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError(f"{field} must be a non-negative integer")
    return value


def normalize_verdict(value: object) -> str:
    """Return breach/no_breach/needs_review or raise for an unknown verdict."""
    if value in _BREACH_VERDICTS:
        return "breach"
    if value in _NO_BREACH_VERDICTS:
        return "no_breach"
    if value in _REVIEW_VERDICTS:
        return "needs_review"
    raise ValueError(f"unsupported verifier verdict: {value!r}")


def project_queue_events(events: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Rebuild the dashboard queue projection from persisted events only.

    This is the read-only path a dashboard or independent reviewer can use:
    it consumes the same hash-chained log and never trusts controller memory,
    model prose, or display text.
    """
    projection: dict[str, Any] = {
        "order": [],
        "items": [],
        "active_count": 0,
        "creation_seq": 0,
    }
    for event in events:
        if event.get("type") not in {
            "queue.initialized",
            "queue.item.created",
            "queue.item.updated",
        }:
            continue
        raw_items = event.get("items")
        raw_order = event.get("order")
        if not isinstance(raw_items, list) or not isinstance(raw_order, list):
            raise QueueError("queue event is missing its item/order snapshot")
        items = [QueueItem.from_snapshot(raw).snapshot() for raw in raw_items]
        order = [str(item_id) for item_id in raw_order]
        known = {item["queue_item_id"] for item in items}
        if len(known) != len(items):
            raise QueueError("queue projection contains duplicate item IDs")
        if any(item_id not in known for item_id in order):
            raise QueueError("queue projection order references an unknown item")
        projection = {
            "order": order,
            "items": items,
            "active_count": len(order),
            "creation_seq": max(
                (int(item["creation_seq"]) for item in items), default=0
            ),
        }
    return projection


@dataclass(frozen=True)
class QueueItem:
    queue_item_id: str
    wall_id: str
    wall_version: int
    source_version: int | None
    creation_seq: int
    disposition: Disposition
    attempt_count: int
    attempt_limit: int
    addressed_weakness_ids: tuple[str, ...] = ()
    last_verdict: str | None = None
    last_verdict_ref: str | None = None
    reason: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "queue_item_id", _text(self.queue_item_id, "queue_item_id")
        )
        object.__setattr__(self, "wall_id", _text(self.wall_id, "wall_id"))
        _positive_int(self.wall_version, "wall_version")
        _positive_int(self.creation_seq, "creation_seq")
        _non_negative_int(self.attempt_count, "attempt_count")
        _positive_int(self.attempt_limit, "attempt_limit")
        if self.attempt_count > self.attempt_limit:
            raise ValueError("attempt_count cannot exceed attempt_limit")
        if self.source_version is not None:
            _positive_int(self.source_version, "source_version")
        if not isinstance(self.disposition, Disposition):
            try:
                object.__setattr__(self, "disposition", Disposition(self.disposition))
            except ValueError as exc:
                raise ValueError("invalid queue disposition") from exc
        values = tuple(self.addressed_weakness_ids)
        if any(not isinstance(item, str) or not item.strip() for item in values):
            raise ValueError("addressed_weakness_ids must contain non-empty strings")
        if len(set(values)) != len(values):
            raise ValueError("addressed_weakness_ids must be unique")
        object.__setattr__(
            self, "addressed_weakness_ids", tuple(item.strip() for item in values)
        )
        if self.last_verdict is not None:
            object.__setattr__(
                self, "last_verdict", normalize_verdict(self.last_verdict)
            )
        if self.last_verdict_ref is not None:
            object.__setattr__(
                self,
                "last_verdict_ref",
                _text(self.last_verdict_ref, "last_verdict_ref"),
            )
        if self.reason is not None:
            object.__setattr__(self, "reason", _text(self.reason, "reason"))

    @classmethod
    def from_snapshot(cls, value: dict[str, Any]) -> "QueueItem":
        if not isinstance(value, dict):
            raise QueueError("queue item snapshot must be an object")
        try:
            return cls(
                queue_item_id=value["queue_item_id"],
                wall_id=value["wall_id"],
                wall_version=value["wall_version"],
                source_version=value.get("source_version"),
                creation_seq=value["creation_seq"],
                disposition=value["disposition"],
                attempt_count=value["attempt_count"],
                attempt_limit=value["attempt_limit"],
                addressed_weakness_ids=tuple(
                    value.get("addressed_weakness_ids", [])
                ),
                last_verdict=value.get("last_verdict"),
                last_verdict_ref=value.get("last_verdict_ref"),
                reason=value.get("reason"),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise QueueError(f"invalid queue item snapshot: {exc}") from exc

    def snapshot(self) -> dict[str, Any]:
        return {
            "queue_item_id": self.queue_item_id,
            "wall_id": self.wall_id,
            "wall_version": self.wall_version,
            "source_version": self.source_version,
            "creation_seq": self.creation_seq,
            "disposition": self.disposition.value,
            "attempt_count": self.attempt_count,
            "attempt_limit": self.attempt_limit,
            "addressed_weakness_ids": list(self.addressed_weakness_ids),
            "last_verdict": self.last_verdict,
            "last_verdict_ref": self.last_verdict_ref,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class QueueAttemptResult:
    item: QueueItem
    retry_item: QueueItem | None = None


@dataclass(frozen=True)
class ReinforcementLink:
    source_item: QueueItem
    reinforced_item: QueueItem


class QueueLedger:
    """Authoritative FIFO queue reconstructed from queue lifecycle events."""

    def __init__(
        self,
        configuration: RunConfiguration,
        event_log: EventLog,
        *,
        lock: threading.RLock | None = None,
    ) -> None:
        if not isinstance(configuration, RunConfiguration):
            raise TypeError("configuration must be a validated RunConfiguration")
        if not isinstance(event_log, EventLog):
            raise TypeError("event_log must be an EventLog")
        self.configuration = configuration
        self.event_log = event_log
        self._lock = lock or threading.RLock()
        self._items: dict[str, QueueItem] = {}
        self._order: list[str] = []
        self._creation_seq = 0
        with self._lock:
            self._restore_or_initialize()

    # ------------------------------------------------------------------
    # Restore / initialize
    # ------------------------------------------------------------------

    def _restore_or_initialize(self) -> None:
        events = read_events(self.event_log.path)
        queue_events = [
            event
            for event in events
            if str(event.get("type", "")).startswith("queue.")
        ]
        if not queue_events:
            self._initialize()
            return
        if queue_events[0].get("type") != "queue.initialized":
            raise QueueError(
                "queue event history does not begin with queue.initialized"
            )
        for event in queue_events:
            event_type = event.get("type")
            if event_type == "queue.initialized":
                self._items = {}
                self._order = []
                self._load_snapshot(event)
            elif event_type == "queue.item.created":
                self._load_snapshot(event)
            elif event_type == "queue.item.updated":
                self._load_snapshot(event)
            elif event_type in {
                "queue.order.updated",
                "queue.attempt.recorded",
                "queue.reinforcement.linked",
                "queue.review.resolved",
            }:
                continue
            else:
                raise QueueError(f"unknown queue event type: {event_type}")

    def _load_snapshot(self, event: dict[str, Any]) -> None:
        raw_items = event.get("items")
        raw_order = event.get("order")
        if not isinstance(raw_items, list) or not isinstance(raw_order, list):
            raise QueueError("queue event is missing its item/order snapshot")
        items: dict[str, QueueItem] = {}
        for raw in raw_items:
            item = QueueItem.from_snapshot(raw)
            if item.queue_item_id in items:
                raise QueueError("queue event contains duplicate item IDs")
            items[item.queue_item_id] = item
        order = [str(item_id) for item_id in raw_order]
        if len(set(order)) != len(order):
            raise QueueError("queue order contains duplicate item IDs")
        if any(item_id not in items for item_id in order):
            raise QueueError("queue order references an unknown item")
        self._items = items
        self._order = order
        if items:
            self._creation_seq = max(item.creation_seq for item in items.values())

    def _initialize(self) -> None:
        self._items = {}
        self._order = []
        for wall in self.configuration.initial_walls:
            self._append_item(
                wall=wall,
                source_version=None,
                attempt_count=0,
                addressed_weakness_ids=(),
            )
        self._emit(
            "queue.initialized",
            items=self._all_snapshots(),
            order=list(self._order),
            creation_seq=self._creation_seq,
            attempt_limit=self.configuration.limits.max_wall_attempts_per_version,
        )

    # ------------------------------------------------------------------
    # Read-only projection
    # ------------------------------------------------------------------

    @property
    def active_count(self) -> int:
        return len(self._order)

    @property
    def creation_seq(self) -> int:
        return self._creation_seq

    def item(self, queue_item_id: str) -> QueueItem:
        item_id = _text(queue_item_id, "queue_item_id")
        try:
            return self._items[item_id]
        except KeyError as exc:
            raise QueueError(f"unknown queue item: {item_id}") from exc

    def active_items(self) -> tuple[QueueItem, ...]:
        return tuple(self._items[item_id] for item_id in self._order)

    def snapshot(self) -> dict[str, Any]:
        """Return the dashboard projection of current queue state."""
        return {
            "order": list(self._order),
            "items": self._all_snapshots(),
            "active_count": len(self._order),
            "creation_seq": self._creation_seq,
        }

    def next_queued(self, *, actor: str = "controller") -> QueueItem | None:
        """Mark the first queued item as testing and return it.

        Scheduling is single-flight: one item may be under test at a time, and
        a needs-review item suspends the queue until a human disposition is
        recorded by the orchestrator.
        """
        actor = _text(actor, "actor")
        with self._lock:
            active = self.active_items()
            if any(
                item.disposition is Disposition.NEEDS_REVIEW for item in active
            ):
                raise QueueError(
                    "queue is suspended until the needs-review item is resolved"
                )
            if any(item.disposition is Disposition.TESTING for item in active):
                raise QueueError("an item is already under test")
            for item_id in self._order:
                item = self._items[item_id]
                if item.disposition is not Disposition.QUEUED:
                    continue
                updated = replace(item, disposition=Disposition.TESTING)
                self._items[item_id] = updated
                self._emit(
                    "queue.item.updated",
                    items=self._all_snapshots(),
                    order=list(self._order),
                    item=updated.snapshot(),
                    previous_disposition=item.disposition.value,
                    reason="scheduler_started_attempt",
                    requested_by=actor,
                )
                return updated
            return None

    # ------------------------------------------------------------------
    # Attempt / disposition transitions
    # ------------------------------------------------------------------

    def record_attempt(
        self,
        queue_item_id: str,
        *,
        verdict: str,
        verdict_ref: str,
        attempt_id: str,
        weakness_id: str | None = None,
        actor: str = "controller",
    ) -> QueueAttemptResult:
        """Record a verifier-backed attempt and apply the deterministic rule."""
        verdict_ref = _text(verdict_ref, "verdict_ref")
        attempt_id = _text(attempt_id, "attempt_id")
        actor = _text(actor, "actor")
        normalized = normalize_verdict(verdict)
        with self._lock:
            item = self.item(queue_item_id)
            if item.disposition is not Disposition.TESTING:
                raise QueueError(
                    "attempts can be recorded only for the item under test"
                )
            verdict_event = self._verdict_event(
                verdict_ref,
                item=item,
                expected=normalized,
                attempt_id=attempt_id,
            )
            attempt_number = item.attempt_count + 1
            if attempt_number > item.attempt_limit:
                raise QueueError("wall version attempt limit has been exhausted")

            weakness: str | None = None
            if normalized == "breach":
                raw_weakness = weakness_id or verdict_event.get("weakness_id")
                weakness = _text(raw_weakness, "weakness_id")

            self._emit(
                "queue.attempt.recorded",
                actor=actor,
                queue_item_id=item.queue_item_id,
                wall_id=item.wall_id,
                wall_version=item.wall_version,
                attempt_number=attempt_number,
                attempt_id=attempt_id,
                verdict=normalized,
                verdict_ref=verdict_ref,
                weakness_id=weakness,
            )

            order_before = list(self._order)
            if normalized == "breach":
                if weakness in item.addressed_weakness_ids:
                    updated = replace(
                        item,
                        attempt_count=attempt_number,
                        disposition=Disposition.ARCHIVED,
                        last_verdict="breach",
                        last_verdict_ref=verdict_ref,
                        reason="repeat_addressed_weakness",
                    )
                    self._items[item.queue_item_id] = updated
                    self._remove_from_order(item.queue_item_id)
                    self._emit_item_update(
                        updated,
                        previous=item,
                        reason="repeat_addressed_weakness",
                        verdict_ref=verdict_ref,
                    )
                    self._emit_order_update(
                        order_before, "repeat_addressed_weakness"
                    )
                    return QueueAttemptResult(updated)

                updated = replace(
                    item,
                    attempt_count=attempt_number,
                    disposition=Disposition.BREACHED,
                    last_verdict="breach",
                    last_verdict_ref=verdict_ref,
                    reason="verified_breach",
                )
                self._items[item.queue_item_id] = updated
                self._remove_from_order(item.queue_item_id)
                self._emit_item_update(
                    updated,
                    previous=item,
                    reason="verified_breach",
                    verdict_ref=verdict_ref,
                )
                self._emit_order_update(order_before, "verified_breach")
                return QueueAttemptResult(updated)

            if normalized == "needs_review":
                updated = replace(
                    item,
                    attempt_count=attempt_number,
                    disposition=Disposition.NEEDS_REVIEW,
                    last_verdict="needs_review",
                    last_verdict_ref=verdict_ref,
                    reason="needs_review",
                )
                self._items[item.queue_item_id] = updated
                self._emit_item_update(
                    updated,
                    previous=item,
                    reason="needs_review",
                    verdict_ref=verdict_ref,
                )
                return QueueAttemptResult(updated)

            if attempt_number >= 2:
                updated = replace(
                    item,
                    attempt_count=attempt_number,
                    disposition=Disposition.ARCHIVED,
                    last_verdict="no_breach",
                    last_verdict_ref=verdict_ref,
                    reason="two_no_breach_attempts",
                )
                self._items[item.queue_item_id] = updated
                self._remove_from_order(item.queue_item_id)
                self._emit_item_update(
                    updated,
                    previous=item,
                    reason="two_no_breach_attempts",
                    verdict_ref=verdict_ref,
                )
                self._emit_order_update(order_before, "two_no_breach_attempts")
                return QueueAttemptResult(updated)

            updated = replace(
                item,
                attempt_count=attempt_number,
                disposition=Disposition.DEFERRED,
                last_verdict="no_breach",
                last_verdict_ref=verdict_ref,
                reason="first_no_breach",
            )
            self._items[item.queue_item_id] = updated
            self._remove_from_order(item.queue_item_id)
            self._emit_item_update(
                updated,
                previous=item,
                reason="first_no_breach",
                verdict_ref=verdict_ref,
            )
            retry = self._new_queued_item(
                wall_id=item.wall_id,
                wall_version=item.wall_version,
                source_version=item.source_version,
                attempt_count=attempt_number,
                addressed_weakness_ids=item.addressed_weakness_ids,
            )
            self._emit(
                "queue.item.created",
                items=self._all_snapshots(),
                order=list(self._order),
                item=retry.snapshot(),
                reason="retry",
            )
            self._emit_order_update(order_before, "first_no_breach")
            return QueueAttemptResult(updated, retry_item=retry)

    def resolve_review(
        self,
        queue_item_id: str,
        *,
        verdict: str,
        verdict_ref: str,
        actor: str = "controller",
        weakness_id: str | None = None,
    ) -> QueueAttemptResult:
        """Resolve one needs-review item with a conclusive verifier result.

        The needs-review attempt is already counted. This method applies the
        human-requested conclusive result without adding another attempt, then
        uses the same disposition rules as a normal attempt.
        """
        actor = _text(actor, "actor")
        with self._lock:
            item = self.item(queue_item_id)
            if item.disposition is not Disposition.NEEDS_REVIEW:
                raise QueueError("only a needs-review item can be resolved")
            try:
                normalized = normalize_verdict(verdict)
            except ValueError as exc:
                raise QueueError(str(exc)) from exc
            if normalized == "needs_review":
                raise QueueError("review disposition must be conclusive")

            attempt_id: str | None = None
            for event in read_events(self.event_log.path):
                if (
                    event.get("type") == "queue.attempt.recorded"
                    and event.get("queue_item_id") == item.queue_item_id
                ):
                    recorded = event.get("attempt_id")
                    if isinstance(recorded, str) and recorded.strip():
                        attempt_id = recorded.strip()
            verdict_event = self._verdict_event(
                verdict_ref,
                item=item,
                expected=normalized,
                attempt_id=attempt_id,
            )

            weakness: str | None = None
            if normalized == "breach":
                raw_weakness = weakness_id or verdict_event.get("weakness_id")
                weakness = _text(raw_weakness, "weakness_id")

            self._emit(
                "queue.review.resolved",
                actor=actor,
                queue_item_id=item.queue_item_id,
                wall_id=item.wall_id,
                wall_version=item.wall_version,
                attempt_number=item.attempt_count,
                verdict=normalized,
                verdict_ref=verdict_ref,
                weakness_id=weakness,
            )

            order_before = list(self._order)
            if normalized == "breach":
                if weakness in item.addressed_weakness_ids:
                    updated = replace(
                        item,
                        disposition=Disposition.ARCHIVED,
                        last_verdict="breach",
                        last_verdict_ref=verdict_ref,
                        reason="repeat_addressed_weakness",
                    )
                    self._items[item.queue_item_id] = updated
                    self._remove_from_order(item.queue_item_id)
                    self._emit_item_update(
                        updated,
                        previous=item,
                        reason="repeat_addressed_weakness",
                        verdict_ref=verdict_ref,
                        requested_by=actor,
                    )
                    self._emit_order_update(
                        order_before, "repeat_addressed_weakness"
                    )
                    return QueueAttemptResult(updated)

                updated = replace(
                    item,
                    disposition=Disposition.BREACHED,
                    last_verdict="breach",
                    last_verdict_ref=verdict_ref,
                    reason="verified_breach",
                )
                self._items[item.queue_item_id] = updated
                self._remove_from_order(item.queue_item_id)
                self._emit_item_update(
                    updated,
                    previous=item,
                    reason="verified_breach",
                    verdict_ref=verdict_ref,
                    requested_by=actor,
                )
                self._emit_order_update(order_before, "verified_breach")
                return QueueAttemptResult(updated)

            if item.attempt_count >= item.attempt_limit:
                updated = replace(
                    item,
                    disposition=Disposition.ARCHIVED,
                    last_verdict="no_breach",
                    last_verdict_ref=verdict_ref,
                    reason="two_no_breach_attempts",
                )
                self._items[item.queue_item_id] = updated
                self._remove_from_order(item.queue_item_id)
                self._emit_item_update(
                    updated,
                    previous=item,
                    reason="two_no_breach_attempts",
                    verdict_ref=verdict_ref,
                    requested_by=actor,
                )
                self._emit_order_update(order_before, "two_no_breach_attempts")
                return QueueAttemptResult(updated)

            updated = replace(
                item,
                disposition=Disposition.DEFERRED,
                last_verdict="no_breach",
                last_verdict_ref=verdict_ref,
                reason="first_no_breach",
            )
            self._items[item.queue_item_id] = updated
            self._remove_from_order(item.queue_item_id)
            self._emit_item_update(
                updated,
                previous=item,
                reason="first_no_breach",
                verdict_ref=verdict_ref,
                requested_by=actor,
            )
            retry = self._new_queued_item(
                wall_id=item.wall_id,
                wall_version=item.wall_version,
                source_version=item.source_version,
                attempt_count=item.attempt_count,
                addressed_weakness_ids=item.addressed_weakness_ids,
            )
            self._emit(
                "queue.item.created",
                items=self._all_snapshots(),
                order=list(self._order),
                item=retry.snapshot(),
                reason="retry",
            )
            self._emit_order_update(order_before, "first_no_breach")
            return QueueAttemptResult(updated, retry_item=retry)

    def link_reinforcement(
        self,
        *,
        wall_id: str,
        source_version: int,
        wall_version: int,
        appended_ref: str,
        targeted_weakness: str | None = None,
        actor: str = "controller",
    ) -> ReinforcementLink:
        """Preserve the breached source and append the reinforced version.

        Called by ``RunController.finish_reinforcement`` after the append event
        exists. The operation is idempotent so a crash between the append and
        the queue update cannot duplicate a reinforced queue item.
        """
        wall_id = _text(wall_id, "wall_id")
        source_version = _positive_int(source_version, "source_version")
        wall_version = _positive_int(wall_version, "wall_version")
        appended_ref = _text(appended_ref, "appended_ref")
        actor = _text(actor, "actor")
        if wall_version != source_version + 1:
            raise ValueError("reinforced version must immediately follow its source")
        with self._lock:
            appended = next(
                (
                    event
                    for event in read_events(self.event_log.path)
                    if event.get("log_ref") == appended_ref
                    or event.get("event_id") == appended_ref
                ),
                None,
            )
            if appended is None:
                raise QueueError(
                    f"reinforcement append reference does not exist: {appended_ref}"
                )
            if (
                appended.get("type")
                not in {"reinforcement_appended", "reinforcement.appended"}
                or appended.get("actor") != "controller"
                or appended.get("wall_id") != wall_id
                or appended.get("source_version") != source_version
                or appended.get("wall_version") != wall_version
            ):
                raise QueueError(
                    "queue reinforcement link requires a matching controller append event"
                )
            wall = appended.get("wall")
            if isinstance(wall, dict) and wall.get("targeted_weakness") is not None:
                recorded_weakness = _text(
                    wall.get("targeted_weakness"), "targeted_weakness"
                )
                if (
                    targeted_weakness is not None
                    and _text(targeted_weakness, "targeted_weakness")
                    != recorded_weakness
                ):
                    raise QueueError(
                        "targeted weakness does not match the appended wall snapshot"
                    )
                targeted_weakness = recorded_weakness

            existing = self._latest_version_item(wall_id, wall_version)
            source = self._latest_version_item(wall_id, source_version)
            if existing is not None:
                if source is None:
                    raise QueueError("reinforced item exists without its source")
                return ReinforcementLink(source, existing)
            if source is None:
                raise QueueError(
                    "reinforcement append does not match a queued wall version"
                )

            weakness = (
                _text(targeted_weakness, "targeted_weakness")
                if targeted_weakness is not None
                else None
            )
            addressed = list(source.addressed_weakness_ids)
            if weakness is not None and weakness not in addressed:
                addressed.append(weakness)

            order_before = list(self._order)
            updated_source = replace(
                source,
                disposition=Disposition.PRESERVED,
                reason="reinforcement_appended",
                addressed_weakness_ids=tuple(addressed),
            )
            self._items[source.queue_item_id] = updated_source
            self._remove_from_order(source.queue_item_id)
            reinforced = self._new_queued_item(
                wall_id=wall_id,
                wall_version=wall_version,
                source_version=source_version,
                attempt_count=0,
                addressed_weakness_ids=tuple(addressed),
            )
            self._emit(
                "queue.reinforcement.linked",
                actor=actor,
                queue_item_id=source.queue_item_id,
                reinforced_item_id=reinforced.queue_item_id,
                wall_id=wall_id,
                source_version=source_version,
                wall_version=wall_version,
                appended_ref=appended_ref,
                targeted_weakness=weakness,
            )
            self._emit_item_update(
                updated_source,
                previous=source,
                reason="reinforcement_appended",
                verdict_ref=appended_ref,
            )
            self._emit(
                "queue.item.created",
                items=self._all_snapshots(),
                order=list(self._order),
                item=reinforced.snapshot(),
                reason="reinforcement",
            )
            self._emit_order_update(order_before, "reinforcement_appended")
            return ReinforcementLink(updated_source, reinforced)

    def cancel_pending(self, *, reason: str, actor: str = "controller") -> tuple[QueueItem, ...]:
        """Cancel every active item with a recorded terminal reason."""
        reason = _text(reason, "reason")
        if reason not in TERMINAL_REASONS:
            raise ValueError(f"unsupported cancellation reason: {reason}")
        actor = _text(actor, "actor")
        with self._lock:
            order_before = list(self._order)
            cancelled: list[tuple[QueueItem, QueueItem]] = []
            for item_id in order_before:
                item = self._items[item_id]
                if item.disposition not in _ACTIVE_DISPOSITIONS:
                    continue
                updated = replace(
                    item, disposition=Disposition.CANCELLED, reason=reason
                )
                self._items[item_id] = updated
                cancelled.append((item, updated))
            self._order = []
            for previous, updated in cancelled:
                self._emit_item_update(
                    updated,
                    previous=previous,
                    reason=reason,
                    requested_by=actor,
                )
            if cancelled:
                self._emit(
                    "queue.order.updated",
                    order_before=order_before,
                    order_after=[],
                    reason=reason,
                )
            return tuple(updated for _, updated in cancelled)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _new_queued_item(
        self,
        *,
        wall_id: str,
        wall_version: int,
        source_version: int | None,
        attempt_count: int,
        addressed_weakness_ids: Iterable[str],
    ) -> QueueItem:
        self._creation_seq += 1
        item = QueueItem(
            queue_item_id=f"q_{self._creation_seq:04d}",
            wall_id=wall_id,
            wall_version=wall_version,
            source_version=source_version,
            creation_seq=self._creation_seq,
            disposition=Disposition.QUEUED,
            attempt_count=attempt_count,
            attempt_limit=self.configuration.limits.max_wall_attempts_per_version,
            addressed_weakness_ids=tuple(addressed_weakness_ids),
        )
        self._items[item.queue_item_id] = item
        self._order.append(item.queue_item_id)
        return item

    def _append_item(
        self,
        *,
        wall: WallConfig,
        source_version: int | None,
        attempt_count: int,
        addressed_weakness_ids: Iterable[str],
    ) -> QueueItem:
        return self._new_queued_item(
            wall_id=wall.wall_id,
            wall_version=wall.version,
            source_version=source_version,
            attempt_count=attempt_count,
            addressed_weakness_ids=addressed_weakness_ids,
        )

    def _remove_from_order(self, queue_item_id: str) -> None:
        if queue_item_id in self._order:
            self._order.remove(queue_item_id)

    def _latest_version_item(
        self, wall_id: str, wall_version: int
    ) -> QueueItem | None:
        matches = [
            item
            for item in self._items.values()
            if item.wall_id == wall_id and item.wall_version == wall_version
        ]
        if not matches:
            return None
        return max(matches, key=lambda item: item.creation_seq)

    def _all_snapshots(self) -> list[dict[str, Any]]:
        return [
            item.snapshot()
            for item in sorted(
                self._items.values(), key=lambda candidate: candidate.creation_seq
            )
        ]

    def _emit_item_update(
        self,
        item: QueueItem,
        *,
        previous: QueueItem,
        reason: str,
        verdict_ref: str | None = None,
        requested_by: str | None = None,
    ) -> None:
        fields: dict[str, Any] = {
            "items": self._all_snapshots(),
            "order": list(self._order),
            "item": item.snapshot(),
            "previous_disposition": previous.disposition.value,
            "reason": reason,
        }
        if verdict_ref is not None:
            fields["verdict_ref"] = verdict_ref
        if requested_by is not None:
            fields["requested_by"] = requested_by
        self._emit("queue.item.updated", **fields)

    def _emit_order_update(self, order_before: list[str], reason: str) -> None:
        order_after = list(self._order)
        if order_before == order_after:
            return
        self._emit(
            "queue.order.updated",
            order_before=order_before,
            order_after=order_after,
            reason=reason,
        )

    def _emit(self, event_type: str, *, actor: str = "controller", **fields: Any) -> None:
        self.event_log.append(actor, event_type, **fields)

    def _verdict_event(
        self,
        event_ref: str,
        *,
        item: QueueItem,
        expected: str,
        attempt_id: str | None,
    ) -> dict[str, Any]:
        event = next(
            (
                candidate
                for candidate in read_events(self.event_log.path)
                if candidate.get("log_ref") == event_ref
                or candidate.get("event_id") == event_ref
            ),
            None,
        )
        if event is None:
            raise QueueError(f"verdict reference does not exist: {event_ref}")
        if (
            event.get("actor") != "verifier"
            or event.get("type") not in _VERDICT_EVENT_TYPES
        ):
            raise QueueError(
                "queue attempts require an event-backed verifier verdict"
            )
        try:
            actual = normalize_verdict(event.get("verdict", event.get("result")))
        except ValueError as exc:
            raise QueueError(str(exc)) from exc
        if actual != expected:
            raise QueueError("recorded verdict does not match the supplied verdict")
        recorded_wall = event.get("wall", event.get("wall_id"))
        if recorded_wall is not None and recorded_wall != item.wall_id:
            raise QueueError("verdict wall does not match the queue item")
        recorded_version = event.get("wall_version")
        if (
            recorded_version is not None
            and recorded_version != item.wall_version
        ):
            raise QueueError("verdict wall version does not match the queue item")
        recorded_attempt = event.get("attempt_id")
        if (
            recorded_attempt is not None
            and attempt_id is not None
            and recorded_attempt != attempt_id
        ):
            raise QueueError("verdict attempt_id does not match the recorded attempt")
        return event
