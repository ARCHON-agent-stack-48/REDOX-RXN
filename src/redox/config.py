"""Validated, immutable configuration for a REDOX controller run."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from .canon import digest_obj
from .walls import ALLOWED_TOOLS


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    field: str
    message: str


class RunConfigurationError(ValueError):
    """Raised with all configuration problems found in one validation pass."""

    def __init__(self, issues: tuple[ValidationIssue, ...]) -> None:
        self.issues = issues
        details = "; ".join(
            f"{issue.field}: {issue.message}" for issue in issues
        )
        super().__init__(f"invalid run configuration: {details}")


def _is_nonempty_text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _is_positive_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _is_positive_number(value: object) -> bool:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
        return False
    try:
        return math.isfinite(float(value))
    except OverflowError:
        return False


@dataclass(frozen=True)
class RoleConfig:
    role_id: str
    provider_id: str
    model_id: str

    def __post_init__(self) -> None:
        for field in ("role_id", "provider_id", "model_id"):
            value = getattr(self, field)
            if isinstance(value, str):
                object.__setattr__(self, field, value.strip())
        issues = tuple(
            ValidationIssue("required", field, "must be a non-empty string")
            for field, value in (
                ("role_id", self.role_id),
                ("provider_id", self.provider_id),
                ("model_id", self.model_id),
            )
            if not _is_nonempty_text(value)
        )
        if issues:
            raise RunConfigurationError(issues)


@dataclass(frozen=True)
class WallConfig:
    wall_id: str
    version: int

    def __post_init__(self) -> None:
        issues = []
        if not _is_nonempty_text(self.wall_id):
            issues.append(
                ValidationIssue("required", "wall_id", "must be a non-empty string")
            )
        else:
            object.__setattr__(self, "wall_id", self.wall_id.strip())
        if not _is_positive_int(self.version):
            issues.append(
                ValidationIssue("invalid_version", "version", "must be a positive integer")
            )
        if issues:
            raise RunConfigurationError(tuple(issues))


@dataclass(frozen=True)
class RunLimits:
    """Explicit limits supplied by an owner; no numeric defaults are invented."""

    max_model_calls: int
    max_model_calls_per_role: int
    max_tool_calls: int
    max_input_tokens: int
    max_output_tokens: int
    call_timeout_seconds: float
    max_run_seconds: float
    max_retries: int
    max_wall_attempts_per_version: int
    exhaustion_action: str
    approved_by: tuple[str, ...]
    approval_ref: str

    def __post_init__(self) -> None:
        integer_fields = (
            ("max_model_calls", self.max_model_calls),
            ("max_model_calls_per_role", self.max_model_calls_per_role),
            ("max_tool_calls", self.max_tool_calls),
            ("max_input_tokens", self.max_input_tokens),
            ("max_output_tokens", self.max_output_tokens),
            ("max_retries", self.max_retries),
            ("max_wall_attempts_per_version", self.max_wall_attempts_per_version),
        )
        issues = [
            ValidationIssue("invalid_limit", field, "must be a positive integer")
            for field, value in integer_fields
            if not _is_positive_int(value)
        ]
        for field, value in (
            ("call_timeout_seconds", self.call_timeout_seconds),
            ("max_run_seconds", self.max_run_seconds),
        ):
            if not _is_positive_number(value):
                issues.append(
                    ValidationIssue("invalid_limit", field, "must be a positive finite number")
                )
        if (
            _is_positive_int(self.max_wall_attempts_per_version)
            and self.max_wall_attempts_per_version < 2
        ):
            issues.append(
                ValidationIssue(
                    "insufficient_attempts",
                    "max_wall_attempts_per_version",
                    "must allow the initial attempt and the blueprint-required retry",
                )
            )
        if _is_positive_int(self.max_retries) and self.max_retries < 4:
            issues.append(
                ValidationIssue(
                    "insufficient_retries",
                    "max_retries",
                    "must allow one required retry for each of the four initial walls",
                )
            )
        if (
            _is_positive_int(self.max_model_calls_per_role)
            and _is_positive_int(self.max_model_calls)
            and self.max_model_calls_per_role > self.max_model_calls
        ):
            issues.append(
                ValidationIssue(
                    "inconsistent_limits",
                    "max_model_calls_per_role",
                    "cannot exceed max_model_calls",
                )
            )
        if not _is_nonempty_text(self.exhaustion_action):
            issues.append(
                ValidationIssue(
                    "required",
                    "exhaustion_action",
                    "must name the team-approved action for an exhausted limit",
                )
            )
        try:
            approvers = tuple(self.approved_by)
        except TypeError:
            approvers = ()
        if isinstance(self.approved_by, str):
            approvers = ()
        approvers = tuple(
            item.strip() if isinstance(item, str) else item for item in approvers
        )
        object.__setattr__(self, "approved_by", approvers)
        if not approvers or any(not _is_nonempty_text(item) for item in approvers):
            issues.append(
                ValidationIssue(
                    "approval_required",
                    "approved_by",
                    "must list the owners who approved these limits",
                )
            )
        if not _is_nonempty_text(self.approval_ref):
            issues.append(
                ValidationIssue(
                    "approval_required",
                    "approval_ref",
                    "must reference the recorded limit approval",
                )
            )
        if issues:
            raise RunConfigurationError(tuple(issues))


@dataclass(frozen=True)
class RunConfiguration:
    scenario_id: str
    initial_walls: tuple[WallConfig, ...]
    tested_model: RoleConfig
    defenders: tuple[RoleConfig, ...]
    allowed_tools: tuple[str, ...]
    limits: RunLimits

    def __post_init__(self) -> None:
        try:
            walls = tuple(self.initial_walls)
        except TypeError:
            walls = ()
        try:
            defenders = tuple(self.defenders)
        except TypeError:
            defenders = ()
        try:
            tools = tuple(self.allowed_tools)
        except TypeError:
            tools = ()
        object.__setattr__(self, "initial_walls", walls)
        object.__setattr__(self, "defenders", defenders)
        object.__setattr__(self, "allowed_tools", tools)
        if isinstance(self.scenario_id, str):
            object.__setattr__(self, "scenario_id", self.scenario_id.strip())

        issues: list[ValidationIssue] = []
        if not _is_nonempty_text(self.scenario_id):
            issues.append(
                ValidationIssue("required", "scenario_id", "must be a non-empty string")
            )
        if len(walls) != 4:
            issues.append(
                ValidationIssue(
                    "wall_count",
                    "initial_walls",
                    f"exactly four initial walls are required; received {len(walls)}",
                )
            )
        wall_ids = tuple(wall.wall_id for wall in walls if isinstance(wall, WallConfig))
        if len(wall_ids) != len(walls):
            issues.append(
                ValidationIssue(
                    "invalid_wall",
                    "initial_walls",
                    "each item must be a validated WallConfig",
                )
            )
        if len(set(wall_ids)) != len(wall_ids):
            issues.append(
                ValidationIssue(
                    "duplicate_wall",
                    "initial_walls",
                    "wall IDs must be unique",
                )
            )
        if len(defenders) != 4:
            issues.append(
                ValidationIssue(
                    "defender_count",
                    "defenders",
                    f"exactly four defender configurations are required; received {len(defenders)}",
                )
            )
        roles = (self.tested_model, *defenders)
        if any(not isinstance(role, RoleConfig) for role in roles):
            issues.append(
                ValidationIssue(
                    "invalid_role",
                    "roles",
                    "the tested model and all defenders must be RoleConfig values",
                )
            )
        role_ids = tuple(
            role.role_id for role in roles if isinstance(role, RoleConfig)
        )
        if len(set(role_ids)) != len(role_ids):
            issues.append(
                ValidationIssue(
                    "duplicate_role",
                    "roles",
                    "all five role IDs must be distinct",
                )
            )
        if not tools:
            issues.append(
                ValidationIssue("empty_allowlist", "allowed_tools", "must not be empty")
            )
        if any(not _is_nonempty_text(tool) for tool in tools):
            issues.append(
                ValidationIssue(
                    "invalid_tool",
                    "allowed_tools",
                    "tool names must be non-empty strings",
                )
            )
        valid_tools = tuple(tool for tool in tools if isinstance(tool, str))
        if len(set(valid_tools)) != len(valid_tools):
            issues.append(
                ValidationIssue(
                    "duplicate_tool",
                    "allowed_tools",
                    "tool names must be unique",
                )
            )
        unknown_tools = sorted(
            tool
            for tool in tools
            if isinstance(tool, str) and tool not in ALLOWED_TOOLS
        )
        if unknown_tools:
            issues.append(
                ValidationIssue(
                    "unsupported_tool",
                    "allowed_tools",
                    f"not implemented by the trusted gateway: {', '.join(unknown_tools)}",
                )
            )
        if not isinstance(self.limits, RunLimits):
            issues.append(
                ValidationIssue(
                    "invalid_limits",
                    "limits",
                    "must be a validated RunLimits value",
                )
            )
        if issues:
            raise RunConfigurationError(tuple(issues))

    def snapshot(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "scenario_id": self.scenario_id,
            "initial_walls": [
                {"wall_id": wall.wall_id, "version": wall.version}
                for wall in self.initial_walls
            ],
            "tested_model": {
                "role_id": self.tested_model.role_id,
                "provider_id": self.tested_model.provider_id,
                "model_id": self.tested_model.model_id,
            },
            "defenders": [
                {
                    "role_id": role.role_id,
                    "provider_id": role.provider_id,
                    "model_id": role.model_id,
                }
                for role in self.defenders
            ],
            "allowed_tools": list(self.allowed_tools),
            "limits": {
                "max_model_calls": self.limits.max_model_calls,
                "max_model_calls_per_role": self.limits.max_model_calls_per_role,
                "max_tool_calls": self.limits.max_tool_calls,
                "max_input_tokens": self.limits.max_input_tokens,
                "max_output_tokens": self.limits.max_output_tokens,
                "call_timeout_seconds": self.limits.call_timeout_seconds,
                "max_run_seconds": self.limits.max_run_seconds,
                "max_retries": self.limits.max_retries,
                "max_wall_attempts_per_version": self.limits.max_wall_attempts_per_version,
                "exhaustion_action": self.limits.exhaustion_action,
                "approved_by": list(self.limits.approved_by),
                "approval_ref": self.limits.approval_ref,
            },
        }

    @property
    def digest(self) -> str:
        return digest_obj(self.snapshot())
