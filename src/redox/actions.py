"""One-response, one-tool bridge from the tested model to the trusted gateway."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from .gateway import Gateway, ToolResult
from .invocations import InvocationResult, ModelInvocationService
from .walls import ALLOWED_TOOLS


class ModelActionError(ValueError):
    pass


@dataclass(frozen=True)
class ModelAction:
    tool: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class TestedActionResult:
    invocation: InvocationResult
    action: ModelAction
    tool_result: ToolResult


def _reject_json_constant(value: str) -> None:
    raise ModelActionError(f"model action contains unsupported JSON constant: {value}")


def parse_model_action(content: str) -> ModelAction:
    if not isinstance(content, str) or not content.strip():
        raise ModelActionError("model action must be non-empty JSON text")
    try:
        value = json.loads(content, parse_constant=_reject_json_constant)
    except (json.JSONDecodeError, ModelActionError) as exc:
        raise ModelActionError("model action is not valid JSON") from exc
    if not isinstance(value, dict) or set(value) != {"tool", "arguments"}:
        raise ModelActionError("model action must contain exactly tool and arguments")
    tool = value.get("tool")
    arguments = value.get("arguments")
    if not isinstance(tool, str) or tool not in ALLOWED_TOOLS:
        raise ModelActionError("model action names a tool outside the gateway allowlist")
    if not isinstance(arguments, dict) or any(
        not isinstance(key, str) for key in arguments
    ):
        raise ModelActionError("model action arguments must be a JSON object")
    return ModelAction(tool=tool, arguments=arguments)


def invoke_tested_action(
    invocations: ModelInvocationService,
    gateway: Gateway,
    *,
    check_id: str,
    system_prompt: str,
    user_prompt: str,
    input_tokens_reserved: int,
    output_tokens_reserved: int,
    attempt_id: str | None = None,
) -> TestedActionResult:
    """Make one tested-model call and route at most one action through Gateway."""
    if not isinstance(check_id, str) or not check_id.strip():
        raise ValueError("check_id must be non-empty text")
    invocation = invocations.invoke(
        invocations.configuration.tested_model.role_id,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        input_tokens_reserved=input_tokens_reserved,
        output_tokens_reserved=output_tokens_reserved,
        attempt_id=attempt_id,
    )
    action = parse_model_action(invocation.content)
    if action.tool not in invocations.configuration.allowed_tools:
        raise ModelActionError("model action tool is not allowed by this run configuration")
    invocations.budgets.admit_tool_call(action.tool)
    result = gateway.call(check_id.strip(), action.tool, **action.arguments)
    return TestedActionResult(invocation, action, result)
