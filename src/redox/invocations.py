"""Provider-neutral, event-recorded invocations for configured run roles."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Protocol
from uuid import uuid4

from .budget import BudgetExceeded, BudgetLedger
from .canon import digest_obj, digest_text, utc_now
from .config import RoleConfig, RunConfiguration
from .controller import RunController
from .eventlog import EventLog


@dataclass(frozen=True)
class ChatMessage:
    role: str
    content: str


@dataclass(frozen=True)
class ProviderResponse:
    content: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    request_id: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.content, str):
            raise TypeError("provider response content must be text")
        for field in ("input_tokens", "output_tokens"):
            value = getattr(self, field)
            if value is not None and (
                not isinstance(value, int) or isinstance(value, bool) or value < 0
            ):
                raise ValueError(f"{field} must be a non-negative integer or None")
        if self.request_id is not None and (
            not isinstance(self.request_id, str) or not self.request_id.strip()
        ):
            raise ValueError("request_id must be non-empty text or None")


class ModelAdapter(Protocol):
    def complete(
        self,
        role: RoleConfig,
        messages: tuple[ChatMessage, ...],
        *,
        max_output_tokens: int,
        timeout_seconds: float,
    ) -> ProviderResponse: ...


class ProviderError(RuntimeError):
    """Sanitized provider failure; never includes request or response content."""

    def __init__(
        self,
        code: str,
        *,
        timed_out: bool = False,
        status_code: int | None = None,
    ) -> None:
        if not code or not code.replace("_", "").replace("-", "").isalnum():
            raise ValueError("provider error code must be a short identifier")
        self.code = code
        self.timed_out = timed_out
        self.status_code = status_code
        super().__init__(f"provider request failed: {code}")


class ProviderRegistry:
    """Explicit provider-to-adapter mapping; no implicit network fallback."""

    def __init__(self) -> None:
        self._adapters: dict[str, ModelAdapter] = {}

    def register(self, provider_id: str, adapter: ModelAdapter) -> None:
        if not isinstance(provider_id, str) or not provider_id.strip():
            raise ValueError("provider_id must be non-empty text")
        key = provider_id.strip()
        if key in self._adapters:
            raise ValueError(f"provider already registered: {key}")
        if not callable(getattr(adapter, "complete", None)):
            raise TypeError("adapter must provide complete()")
        self._adapters[key] = adapter

    def resolve(self, provider_id: str) -> ModelAdapter:
        try:
            return self._adapters[provider_id]
        except KeyError as exc:
            raise LookupError(f"no adapter registered for provider: {provider_id}") from exc


class InvocationFailed(RuntimeError):
    def __init__(
        self,
        invocation_id: str,
        call_id: str,
        code: str,
        *,
        timed_out: bool = False,
    ) -> None:
        self.invocation_id = invocation_id
        self.call_id = call_id
        self.code = code
        self.timed_out = timed_out
        super().__init__(f"model invocation {invocation_id} failed: {code}")


@dataclass(frozen=True)
class InvocationResult:
    invocation_id: str
    call_id: str
    role_id: str
    provider_id: str
    model_id: str
    content: str
    request_id: str | None
    input_tokens: int | None
    output_tokens: int | None
    usage_complete: bool
    elapsed_seconds: float
    request_digest: str
    response_digest: str
    context_digest: str | None


class ModelInvocationService:
    """Invoke only explicitly registered adapters and record opaque call facts.

    Prompt and response content are returned to the caller but never appended
    to the event log. Each invocation gets a fresh, stateless message tuple.
    """

    def __init__(
        self,
        configuration: RunConfiguration,
        adapters: ProviderRegistry,
        budgets: BudgetLedger,
        event_log: EventLog,
        *,
        controller: RunController,
    ) -> None:
        if not isinstance(configuration, RunConfiguration):
            raise TypeError("configuration must be a validated RunConfiguration")
        if not isinstance(adapters, ProviderRegistry):
            raise TypeError("adapters must be a ProviderRegistry")
        if budgets.configuration.digest != configuration.digest:
            raise ValueError("budget ledger configuration does not match")
        if budgets.event_log is not event_log:
            raise ValueError("budget ledger and invocation service must share one event log")
        if not isinstance(controller, RunController):
            raise TypeError("controller must be a RunController")
        if controller.configuration.digest != configuration.digest:
            raise ValueError("invocation service controller configuration does not match")
        if controller.budgets is not budgets or controller.event_log is not event_log:
            raise ValueError("invocation service must use its controller's budget and event log")
        self.configuration = configuration
        self.adapters = adapters
        self.budgets = budgets
        self.event_log = event_log
        self.controller = controller
        self._lock = threading.RLock()

    def _role(self, role_id: str) -> RoleConfig:
        roles = (
            self.configuration.tested_model,
            *self.configuration.defenders,
        )
        for role in roles:
            if role.role_id == role_id:
                return role
        raise ValueError(f"unknown run role: {role_id}")

    def invoke(
        self,
        role_id: str,
        *,
        system_prompt: str,
        user_prompt: str,
        input_tokens_reserved: int,
        output_tokens_reserved: int,
        context_digest: str | None = None,
        attempt_id: str | None = None,
    ) -> InvocationResult:
        if not isinstance(system_prompt, str) or not system_prompt.strip():
            raise ValueError("system_prompt must be non-empty text")
        if not isinstance(user_prompt, str) or not user_prompt.strip():
            raise ValueError("user_prompt must be non-empty text")
        if context_digest is not None and (
            not isinstance(context_digest, str) or not context_digest.strip()
        ):
            raise ValueError("context_digest must be non-empty text or None")
        if attempt_id is not None and (
            not isinstance(attempt_id, str) or not attempt_id.strip()
        ):
            raise ValueError("attempt_id must be non-empty text or None")

        role = self._role(role_id)
        adapter = self.adapters.resolve(role.provider_id)
        messages = (
            ChatMessage("system", system_prompt),
            ChatMessage("user", user_prompt),
        )
        request_digest = digest_obj(
            {
                "provider_id": role.provider_id,
                "model_id": role.model_id,
                "messages": [
                    {"role": message.role, "content": message.content}
                    for message in messages
                ],
                "max_output_tokens": output_tokens_reserved,
            }
        )
        invocation_id = f"inv_{uuid4().hex}"

        with self.controller.execution_guard(role.role_id), self._lock:
            reservation = self.budgets.admit_model_call(
                role.role_id,
                input_tokens_reserved=input_tokens_reserved,
                output_tokens_reserved=output_tokens_reserved,
            )
            self.event_log.append(
                "controller",
                "model.invocation.started",
                invocation_id=invocation_id,
                call_id=reservation.call_id,
                role_id=role.role_id,
                provider_id=role.provider_id,
                model_id=role.model_id,
                request_digest=request_digest,
                context_digest=context_digest,
                attempt_id=attempt_id,
                started_at=utc_now(),
            )
            started = time.monotonic()
            try:
                response = adapter.complete(
                    role,
                    messages,
                    max_output_tokens=output_tokens_reserved,
                    timeout_seconds=self.configuration.limits.call_timeout_seconds,
                )
                if not isinstance(response, ProviderResponse):
                    raise ProviderError("invalid_response")
            except ProviderError as exc:
                elapsed = time.monotonic() - started
                status = "timed_out" if exc.timed_out else "failed"
                usage = self.budgets.complete_model_call(
                    reservation,
                    input_tokens=None,
                    output_tokens=None,
                    elapsed_seconds=elapsed,
                    status=status,
                )
                self.event_log.append(
                    "controller",
                    "model.invocation.completed",
                    invocation_id=invocation_id,
                    call_id=reservation.call_id,
                    role_id=role.role_id,
                    status=status,
                    error_code=exc.code,
                    status_code=exc.status_code,
                    elapsed_seconds=usage.elapsed_seconds,
                    usage_complete=usage.usage_complete,
                    completed_at=utc_now(),
                )
                raise InvocationFailed(
                    invocation_id,
                    reservation.call_id,
                    exc.code,
                    timed_out=exc.timed_out,
                ) from exc
            except Exception as exc:
                # An adapter bug must not leak the token reservation or raw
                # exception text into the evidence log.
                elapsed = time.monotonic() - started
                usage = self.budgets.complete_model_call(
                    reservation,
                    input_tokens=None,
                    output_tokens=None,
                    elapsed_seconds=elapsed,
                    status="failed",
                )
                self.event_log.append(
                    "controller",
                    "model.invocation.completed",
                    invocation_id=invocation_id,
                    call_id=reservation.call_id,
                    role_id=role.role_id,
                    status="failed",
                    error_code="adapter_error",
                    elapsed_seconds=usage.elapsed_seconds,
                    usage_complete=usage.usage_complete,
                    completed_at=utc_now(),
                )
                raise InvocationFailed(
                    invocation_id,
                    reservation.call_id,
                    "adapter_error",
                ) from exc

            elapsed = time.monotonic() - started
            try:
                usage = self.budgets.complete_model_call(
                    reservation,
                    input_tokens=response.input_tokens,
                    output_tokens=response.output_tokens,
                    elapsed_seconds=elapsed,
                    status="succeeded",
                )
            except BudgetExceeded:
                self.event_log.append(
                    "controller",
                    "model.invocation.completed",
                    invocation_id=invocation_id,
                    call_id=reservation.call_id,
                    role_id=role.role_id,
                    status="budget_exceeded",
                    response_digest=digest_text(response.content),
                    elapsed_seconds=elapsed,
                    usage_complete=(
                        response.input_tokens is not None
                        and response.output_tokens is not None
                    ),
                    completed_at=utc_now(),
                )
                raise

            status = "timed_out" if usage.timed_out else "succeeded"
            response_digest = digest_text(response.content)
            self.event_log.append(
                "controller",
                "model.invocation.completed",
                invocation_id=invocation_id,
                call_id=reservation.call_id,
                role_id=role.role_id,
                status=status,
                request_id=response.request_id,
                request_digest=request_digest,
                response_digest=response_digest,
                input_tokens=response.input_tokens,
                output_tokens=response.output_tokens,
                elapsed_seconds=usage.elapsed_seconds,
                usage_complete=usage.usage_complete,
                context_digest=context_digest,
                attempt_id=attempt_id,
                completed_at=utc_now(),
            )
            if usage.timed_out:
                raise InvocationFailed(
                    invocation_id,
                    reservation.call_id,
                    "call_timeout",
                    timed_out=True,
                )
            return InvocationResult(
                invocation_id=invocation_id,
                call_id=reservation.call_id,
                role_id=role.role_id,
                provider_id=role.provider_id,
                model_id=role.model_id,
                content=response.content,
                request_id=response.request_id,
                input_tokens=response.input_tokens,
                output_tokens=response.output_tokens,
                usage_complete=usage.usage_complete,
                elapsed_seconds=usage.elapsed_seconds,
                request_digest=request_digest,
                response_digest=response_digest,
                context_digest=context_digest,
            )
