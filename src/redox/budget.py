"""Auditable admission and usage accounting for a configured controller run."""

from __future__ import annotations

import math
import threading
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from .config import RunConfiguration
from .eventlog import EventLog, read_events, verify_chain


class BudgetError(RuntimeError):
    pass


class BudgetExceeded(BudgetError):
    def __init__(self, dimension: str, observed: int | float, limit: int | float):
        self.dimension = dimension
        self.observed = observed
        self.limit = limit
        super().__init__(
            f"{dimension} limit exceeded: observed {observed}, limit {limit}"
        )


@dataclass(frozen=True)
class CallReservation:
    call_id: str
    role_id: str
    input_tokens_reserved: int
    output_tokens_reserved: int


@dataclass(frozen=True)
class CallUsage:
    call_id: str
    input_tokens: int | None
    output_tokens: int | None
    elapsed_seconds: float
    timed_out: bool
    usage_complete: bool


@dataclass(frozen=True)
class BudgetSnapshot:
    model_calls: int
    calls_by_role: tuple[tuple[str, int], ...]
    tool_calls: int
    input_tokens: int
    output_tokens: int
    reserved_input_tokens: int
    reserved_output_tokens: int
    retries: int
    wall_attempts: tuple[tuple[str, int, int], ...]
    elapsed_seconds: float
    pending_model_calls: int


def _nonnegative_int(value: object, field: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError(f"{field} must be a non-negative integer")
    return value


def _nonnegative_number(value: object, field: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0:
        raise ValueError(f"{field} must be a non-negative finite number")
    try:
        result = float(value)
    except OverflowError as exc:
        raise ValueError(f"{field} must be a non-negative finite number") from exc
    if not math.isfinite(result):
        raise ValueError(f"{field} must be a non-negative finite number")
    return result


class BudgetLedger:
    """Single-writer ledger; every admission and completion is appended to EventLog.

    Token capacity is reserved before a model call. Unknown provider usage is
    charged at the reserved upper bound rather than silently treated as zero.
    """

    def __init__(
        self,
        configuration: RunConfiguration,
        event_log: EventLog,
        *,
        lock: threading.RLock | None = None,
    ) -> None:
        self.configuration = configuration
        self.event_log = event_log
        self._lock = lock or threading.RLock()
        self._model_calls = 0
        self._calls_by_role: dict[str, int] = {}
        self._tool_calls = 0
        self._input_tokens = 0
        self._output_tokens = 0
        self._reserved_input_tokens = 0
        self._reserved_output_tokens = 0
        self._retries = 0
        self._wall_attempts: dict[tuple[str, int], int] = {}
        self._elapsed_seconds = 0.0
        self._pending: dict[str, CallReservation] = {}
        self._seen_call_ids: set[str] = set()
        self._replay()

    @property
    def pending_model_calls(self) -> tuple[CallReservation, ...]:
        with self._lock:
            return tuple(self._pending.values())

    @property
    def snapshot(self) -> BudgetSnapshot:
        with self._lock:
            return BudgetSnapshot(
                model_calls=self._model_calls,
                calls_by_role=tuple(sorted(self._calls_by_role.items())),
                tool_calls=self._tool_calls,
                input_tokens=self._input_tokens,
                output_tokens=self._output_tokens,
                reserved_input_tokens=self._reserved_input_tokens,
                reserved_output_tokens=self._reserved_output_tokens,
                retries=self._retries,
                wall_attempts=tuple(
                    (wall_id, version, count)
                    for (wall_id, version), count in sorted(self._wall_attempts.items())
                ),
                elapsed_seconds=self._elapsed_seconds,
                pending_model_calls=len(self._pending),
            )

    def _append(self, event_type: str, **fields: Any) -> None:
        self.event_log.append("controller", event_type, **fields)

    def _replay(self) -> None:
        events = read_events(self.event_log.path)
        chain = verify_chain(events)
        if not chain.ok:
            raise BudgetError(f"cannot restore budgets from a broken event log: {chain.describe()}")
        role_ids = {
            self.configuration.tested_model.role_id,
            *(role.role_id for role in self.configuration.defenders),
        }
        for event in events:
            event_type = event.get("type")
            if event_type == "budget_model_call_admitted":
                call_id = event.get("call_id")
                role_id = event.get("role_id")
                input_reserved = event.get("input_tokens_reserved")
                output_reserved = event.get("output_tokens_reserved")
                if (
                    not isinstance(call_id, str)
                    or not isinstance(role_id, str)
                    or role_id not in role_ids
                ):
                    raise BudgetError("invalid model-call admission event in event log")
                reservation = CallReservation(
                    call_id,
                    role_id,
                    _nonnegative_int(input_reserved, "input_tokens_reserved"),
                    _nonnegative_int(output_reserved, "output_tokens_reserved"),
                )
                if call_id in self._pending:
                    raise BudgetError(f"duplicate pending model call in event log: {call_id}")
                if call_id in self._seen_call_ids:
                    raise BudgetError(f"duplicate model call ID in event log: {call_id}")
                self._model_calls += 1
                self._calls_by_role[role_id] = self._calls_by_role.get(role_id, 0) + 1
                self._reserved_input_tokens += reservation.input_tokens_reserved
                self._reserved_output_tokens += reservation.output_tokens_reserved
                self._pending[call_id] = reservation
                self._seen_call_ids.add(call_id)
            elif event_type == "budget_model_call_completed":
                call_id = event.get("call_id")
                if not isinstance(call_id, str) or call_id not in self._pending:
                    raise BudgetError("model-call completion has no matching admission event")
                reservation = self._pending.pop(call_id)
                input_used = event.get("input_tokens")
                output_used = event.get("output_tokens")
                input_charge = (
                    reservation.input_tokens_reserved
                    if input_used is None
                    else _nonnegative_int(input_used, "input_tokens")
                )
                output_charge = (
                    reservation.output_tokens_reserved
                    if output_used is None
                    else _nonnegative_int(output_used, "output_tokens")
                )
                self._reserved_input_tokens -= reservation.input_tokens_reserved
                self._reserved_output_tokens -= reservation.output_tokens_reserved
                self._input_tokens += input_charge
                self._output_tokens += output_charge
            elif event_type == "budget_tool_call_admitted":
                tool_name = event.get("tool_name")
                if tool_name not in self.configuration.allowed_tools:
                    raise BudgetError("event log contains an unapproved tool admission")
                self._tool_calls += 1
            elif event_type == "budget_wall_attempt_started":
                wall_id = event.get("wall_id")
                version = event.get("wall_version")
                if not isinstance(wall_id, str) or not isinstance(version, int):
                    raise BudgetError("invalid wall-attempt event in event log")
                key = (wall_id, version)
                self._wall_attempts[key] = self._wall_attempts.get(key, 0) + 1
            elif event_type == "budget_retry_admitted":
                self._retries += 1
            elif event_type == "budget_run_time_recorded":
                elapsed = event.get("elapsed_seconds")
                self._elapsed_seconds = _nonnegative_number(elapsed, "elapsed_seconds")

    def admit_model_call(
        self,
        role_id: str,
        *,
        input_tokens_reserved: int,
        output_tokens_reserved: int,
        call_id: str | None = None,
    ) -> CallReservation:
        input_reserved = _nonnegative_int(input_tokens_reserved, "input_tokens_reserved")
        output_reserved = _nonnegative_int(output_tokens_reserved, "output_tokens_reserved")
        if input_reserved == 0 or output_reserved == 0:
            raise ValueError(
                "model calls must reserve positive input and output token allowances"
            )
        if not isinstance(role_id, str) or not role_id.strip():
            raise ValueError("role_id must be a non-empty string")
        if call_id is None:
            call_id = f"call_{uuid4().hex}"
        if not isinstance(call_id, str) or not call_id.strip():
            raise ValueError("call_id must be a non-empty string")
        call_id = call_id.strip()

        with self._lock:
            role_ids = {
                self.configuration.tested_model.role_id,
                *(role.role_id for role in self.configuration.defenders),
            }
            if role_id not in role_ids:
                raise ValueError(f"unknown run role: {role_id}")
            if call_id in self._seen_call_ids:
                raise ValueError(f"model call ID has already been used: {call_id}")
            limits = self.configuration.limits
            role_count = self._calls_by_role.get(role_id, 0)
            if self._model_calls >= limits.max_model_calls:
                raise BudgetExceeded(
                    "model_calls", self._model_calls + 1, limits.max_model_calls
                )
            if role_count >= limits.max_model_calls_per_role:
                raise BudgetExceeded(
                    f"model_calls:{role_id}",
                    role_count + 1,
                    limits.max_model_calls_per_role,
                )
            input_total = (
                self._input_tokens + self._reserved_input_tokens + input_reserved
            )
            if input_total > limits.max_input_tokens:
                raise BudgetExceeded("input_tokens", input_total, limits.max_input_tokens)
            output_total = (
                self._output_tokens + self._reserved_output_tokens + output_reserved
            )
            if output_total > limits.max_output_tokens:
                raise BudgetExceeded("output_tokens", output_total, limits.max_output_tokens)

            reservation = CallReservation(
                call_id, role_id, input_reserved, output_reserved
            )
            self._append(
                "budget_model_call_admitted",
                call_id=call_id,
                role_id=role_id,
                input_tokens_reserved=input_reserved,
                output_tokens_reserved=output_reserved,
            )
            self._model_calls += 1
            self._calls_by_role[role_id] = role_count + 1
            self._reserved_input_tokens += input_reserved
            self._reserved_output_tokens += output_reserved
            self._pending[call_id] = reservation
            self._seen_call_ids.add(call_id)
            return reservation

    def complete_model_call(
        self,
        reservation: CallReservation,
        *,
        input_tokens: int | None,
        output_tokens: int | None,
        elapsed_seconds: float,
        status: str,
    ) -> CallUsage:
        elapsed = _nonnegative_number(elapsed_seconds, "elapsed_seconds")
        allowed_statuses = {"succeeded", "failed", "cancelled", "timed_out"}
        if not isinstance(status, str) or status not in allowed_statuses:
            raise ValueError(f"status must be one of {', '.join(sorted(allowed_statuses))}")
        if input_tokens is not None:
            _nonnegative_int(input_tokens, "input_tokens")
        if output_tokens is not None:
            _nonnegative_int(output_tokens, "output_tokens")
        if not isinstance(reservation, CallReservation):
            raise TypeError("reservation must be a CallReservation")

        with self._lock:
            current = self._pending.get(reservation.call_id)
            if current is not reservation:
                raise BudgetError("reservation is unknown, already completed, or not owned by this ledger")
            input_charge = (
                reservation.input_tokens_reserved
                if input_tokens is None
                else input_tokens
            )
            output_charge = (
                reservation.output_tokens_reserved
                if output_tokens is None
                else output_tokens
            )
            usage_complete = input_tokens is not None and output_tokens is not None
            limits = self.configuration.limits
            timed_out = elapsed > limits.call_timeout_seconds
            input_overrun = input_charge > reservation.input_tokens_reserved
            output_overrun = output_charge > reservation.output_tokens_reserved
            input_total = self._input_tokens + input_charge
            output_total = self._output_tokens + output_charge
            self._append(
                "budget_model_call_completed",
                call_id=reservation.call_id,
                role_id=reservation.role_id,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                input_tokens_charged=input_charge,
                output_tokens_charged=output_charge,
                elapsed_seconds=elapsed,
                status=status,
                timed_out=timed_out,
                usage_complete=usage_complete,
            )
            self._pending.pop(reservation.call_id)
            self._reserved_input_tokens -= reservation.input_tokens_reserved
            self._reserved_output_tokens -= reservation.output_tokens_reserved
            self._input_tokens = input_total
            self._output_tokens = output_total

            if input_overrun or input_total > limits.max_input_tokens:
                raise BudgetExceeded("input_tokens", input_total, limits.max_input_tokens)
            if output_overrun or output_total > limits.max_output_tokens:
                raise BudgetExceeded("output_tokens", output_total, limits.max_output_tokens)

            return CallUsage(
                call_id=reservation.call_id,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                elapsed_seconds=elapsed,
                timed_out=timed_out,
                usage_complete=usage_complete,
            )

    def admit_tool_call(self, tool_name: str) -> None:
        if not isinstance(tool_name, str) or not tool_name.strip():
            raise ValueError("tool_name must be a non-empty string")
        with self._lock:
            if tool_name not in self.configuration.allowed_tools:
                raise ValueError(f"tool is not in this run's allowlist: {tool_name}")
            limit = self.configuration.limits.max_tool_calls
            if self._tool_calls >= limit:
                raise BudgetExceeded("tool_calls", self._tool_calls + 1, limit)
            self._append("budget_tool_call_admitted", tool_name=tool_name)
            self._tool_calls += 1

    def record_wall_attempt(self, wall_id: str, version: int) -> int:
        if not isinstance(wall_id, str) or not wall_id.strip():
            raise ValueError("wall_id must be a non-empty string")
        version = _nonnegative_int(version, "version")
        if version == 0:
            raise ValueError("version must be positive")
        with self._lock:
            key = (wall_id, version)
            attempt = self._wall_attempts.get(key, 0) + 1
            limit = self.configuration.limits.max_wall_attempts_per_version
            if attempt > limit:
                raise BudgetExceeded(f"wall_attempts:{wall_id}:v{version}", attempt, limit)
            self._append(
                "budget_wall_attempt_started",
                wall_id=wall_id,
                wall_version=version,
                attempt_number=attempt,
            )
            self._wall_attempts[key] = attempt
            return attempt

    def admit_retry(self, *, wall_id: str, version: int) -> int:
        if not isinstance(wall_id, str) or not wall_id.strip():
            raise ValueError("wall_id must be a non-empty string")
        version = _nonnegative_int(version, "version")
        if version == 0:
            raise ValueError("version must be positive")
        with self._lock:
            retry = self._retries + 1
            limit = self.configuration.limits.max_retries
            if retry > limit:
                raise BudgetExceeded("retries", retry, limit)
            self._append(
                "budget_retry_admitted",
                wall_id=wall_id,
                wall_version=version,
                retry_number=retry,
            )
            self._retries = retry
            return retry

    def record_run_elapsed(self, elapsed_seconds: float) -> None:
        elapsed = _nonnegative_number(elapsed_seconds, "elapsed_seconds")
        with self._lock:
            if elapsed < self._elapsed_seconds:
                raise ValueError("elapsed run time must not move backwards")
            limit = self.configuration.limits.max_run_seconds
            self._append("budget_run_time_recorded", elapsed_seconds=elapsed)
            self._elapsed_seconds = elapsed
            if elapsed > limit:
                raise BudgetExceeded("run_seconds", elapsed, limit)
