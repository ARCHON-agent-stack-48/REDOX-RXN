"""Offline validation for a live-run plan.

This module never calls a provider, opens a socket, or prints credential
values. It validates the approved configuration shape and checks that the
named credential environment variables are present. A passing preflight is a
readiness check, not a security approval or a live run.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from .config import (
    RoleConfig,
    RunConfiguration,
    RunConfigurationError,
    RunLimits,
    WallConfig,
)

_PLACEHOLDER_MARKERS = ("REPLACE_ME", "CHANGEME", "YOUR_", "TBD")
_LIMIT_FIELDS = (
    "max_model_calls",
    "max_model_calls_per_role",
    "max_tool_calls",
    "max_input_tokens",
    "max_output_tokens",
    "call_timeout_seconds",
    "max_run_seconds",
    "max_retries",
    "max_wall_attempts_per_version",
    "exhaustion_action",
    "approved_by",
    "approval_ref",
)


class PreflightError(ValueError):
    """The plan file is malformed or incomplete before credential checks."""


@dataclass(frozen=True)
class LivePlan:
    configuration: RunConfiguration
    provider_env: dict[str, str]
    operator: str


@dataclass(frozen=True)
class PreflightResult:
    plan: LivePlan | None
    issues: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.issues and self.plan is not None


def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PreflightError(f"{field} must be a non-empty string")
    return value.strip()


def _role(value: Any, field: str) -> RoleConfig:
    if not isinstance(value, dict):
        raise PreflightError(f"{field} must be an object")
    return RoleConfig(
        role_id=_required_text(value.get("role_id"), f"{field}.role_id"),
        provider_id=_required_text(value.get("provider_id"), f"{field}.provider_id"),
        model_id=_required_text(value.get("model_id"), f"{field}.model_id"),
    )


def _wall(value: Any, field: str) -> WallConfig:
    if not isinstance(value, dict):
        raise PreflightError(f"{field} must be an object")
    version = value.get("version")
    if not isinstance(version, int) or isinstance(version, bool):
        raise PreflightError(f"{field}.version must be an integer")
    return WallConfig(
        wall_id=_required_text(value.get("wall_id"), f"{field}.wall_id"),
        version=version,
    )


def _limits(value: Any) -> RunLimits:
    if not isinstance(value, dict):
        raise PreflightError("limits must be an object")
    missing = [field for field in _LIMIT_FIELDS if field not in value]
    if missing:
        raise PreflightError(f"limits is missing fields: {', '.join(missing)}")
    approved_by = value.get("approved_by")
    if isinstance(approved_by, str):
        approvers = (approved_by,)
    else:
        approvers = tuple(approved_by) if isinstance(approved_by, list) else ()
    return RunLimits(
        max_model_calls=value["max_model_calls"],
        max_model_calls_per_role=value["max_model_calls_per_role"],
        max_tool_calls=value["max_tool_calls"],
        max_input_tokens=value["max_input_tokens"],
        max_output_tokens=value["max_output_tokens"],
        call_timeout_seconds=value["call_timeout_seconds"],
        max_run_seconds=value["max_run_seconds"],
        max_retries=value["max_retries"],
        max_wall_attempts_per_version=value["max_wall_attempts_per_version"],
        exhaustion_action=_required_text(
            value["exhaustion_action"], "limits.exhaustion_action"
        ),
        approved_by=approvers,
        approval_ref=_required_text(value["approval_ref"], "limits.approval_ref"),
    )


def load_plan(path: str | Path) -> LivePlan:
    """Load and structurally validate a live-run plan from JSON."""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        raise PreflightError(f"cannot read plan: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise PreflightError(f"plan is not valid JSON: {exc}") from exc
    if not isinstance(raw, dict):
        raise PreflightError("plan must be a JSON object")

    walls = raw.get("initial_walls")
    if not isinstance(walls, list):
        raise PreflightError("initial_walls must be a list")
    defenders = raw.get("defenders")
    if not isinstance(defenders, list):
        raise PreflightError("defenders must be a list")
    tools = raw.get("allowed_tools")
    if not isinstance(tools, list) or not all(isinstance(item, str) for item in tools):
        raise PreflightError("allowed_tools must be a list of strings")
    provider_env = raw.get("provider_env")
    if not isinstance(provider_env, dict):
        raise PreflightError("provider_env must be an object")

    configuration = RunConfiguration(
        scenario_id=_required_text(raw.get("scenario_id"), "scenario_id"),
        initial_walls=tuple(
            _wall(value, f"initial_walls[{index}]")
            for index, value in enumerate(walls)
        ),
        tested_model=_role(raw.get("tested_model"), "tested_model"),
        defenders=tuple(
            _role(value, f"defenders[{index}]")
            for index, value in enumerate(defenders)
        ),
        allowed_tools=tuple(tools),
        limits=_limits(raw.get("limits")),
    )
    env = {
        _required_text(key, "provider_env role_id"): _required_text(
            value, f"provider_env[{key}]"
        )
        for key, value in provider_env.items()
    }
    return LivePlan(
        configuration=configuration,
        provider_env=env,
        operator=_required_text(raw.get("operator"), "operator"),
    )


def _placeholder_fields(plan: LivePlan) -> list[str]:
    fields: list[str] = []
    roles = (plan.configuration.tested_model, *plan.configuration.defenders)
    for role in roles:
        for field, value in (
            ("provider_id", role.provider_id),
            ("model_id", role.model_id),
        ):
            if any(marker in value.upper() for marker in _PLACEHOLDER_MARKERS):
                fields.append(f"{role.role_id}.{field}")
    if any(
        marker in plan.configuration.limits.approval_ref.upper()
        for marker in _PLACEHOLDER_MARKERS
    ):
        fields.append("limits.approval_ref")
    return fields


def check_plan(
    path: str | Path,
    *,
    environ: Mapping[str, str] | None = None,
    check_env: bool = True,
) -> PreflightResult:
    """Validate a plan and, by default, credential variable presence.

    Credential values are never returned, logged, or compared beyond presence.
    """
    try:
        plan = load_plan(path)
    except PreflightError as exc:
        return PreflightResult(plan=None, issues=(str(exc),))
    except RunConfigurationError as exc:
        return PreflightResult(plan=None, issues=(str(exc),))
    except ValueError as exc:
        return PreflightResult(plan=None, issues=(f"invalid run configuration: {exc}",))

    issues: list[str] = []
    placeholders = _placeholder_fields(plan)
    if placeholders:
        issues.append(
            "replace placeholder values before a live run: "
            + ", ".join(placeholders)
        )

    role_ids = {
        plan.configuration.tested_model.role_id,
        *(role.role_id for role in plan.configuration.defenders),
    }
    env = plan.provider_env
    missing_roles = sorted(role_ids - env.keys())
    extra_roles = sorted(env.keys() - role_ids)
    if missing_roles:
        issues.append(
            "provider_env is missing roles: " + ", ".join(missing_roles)
        )
    if extra_roles:
        issues.append(
            "provider_env names unknown roles: " + ", ".join(extra_roles)
        )
    if check_env:
        environment = os.environ if environ is None else environ
        missing = sorted(
            name for name in env.values() if not environment.get(name, "").strip()
        )
        if missing:
            issues.append(
                "credential environment variables are not set: " + ", ".join(missing)
            )
    return PreflightResult(plan=plan, issues=tuple(issues))
