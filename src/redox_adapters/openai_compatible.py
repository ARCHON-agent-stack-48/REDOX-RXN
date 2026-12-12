"""Opt-in OpenAI-compatible HTTPS adapter; never imported by the core package."""

from __future__ import annotations

import json
import math
import os
from typing import Mapping, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from redox.config import RoleConfig
from redox.invocations import ChatMessage, ProviderError, ProviderResponse

_MAX_RESPONSE_BYTES = 1_048_576


class HttpTransport(Protocol):
    def post(
        self,
        endpoint: str,
        *,
        headers: Mapping[str, str],
        body: bytes,
        timeout_seconds: float,
    ) -> bytes: ...


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class UrllibTransport:
    """Small HTTPS transport with redirects disabled to protect bearer tokens."""

    def post(
        self,
        endpoint: str,
        *,
        headers: Mapping[str, str],
        body: bytes,
        timeout_seconds: float,
    ) -> bytes:
        request = Request(endpoint, data=body, headers=dict(headers), method="POST")
        opener = build_opener(_NoRedirect())
        try:
            with opener.open(request, timeout=timeout_seconds) as response:
                content = response.read(_MAX_RESPONSE_BYTES + 1)
        except HTTPError as exc:
            raise ProviderError(f"http_{exc.code}", status_code=exc.code) from None
        except URLError as exc:
            timed_out = isinstance(exc.reason, TimeoutError)
            code = "transport_timeout" if timed_out else "transport_error"
            raise ProviderError(code, timed_out=timed_out) from None
        except TimeoutError:
            raise ProviderError("transport_timeout", timed_out=True) from None
        if len(content) > _MAX_RESPONSE_BYTES:
            raise ProviderError("response_too_large")
        return content


class OpenAICompatibleAdapter:
    """Text-only chat completion adapter with environment-sourced credentials."""

    def __init__(
        self,
        endpoint: str,
        api_key: str,
        *,
        transport: HttpTransport | None = None,
    ) -> None:
        if not isinstance(endpoint, str):
            raise TypeError("endpoint must be text")
        parsed = urlsplit(endpoint)
        try:
            parsed.port
        except ValueError as exc:
            raise ValueError("endpoint must contain a valid port") from exc
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                "endpoint must be an HTTPS URL without user info, query, or fragment"
            )
        if not isinstance(api_key, str) or not api_key.strip():
            raise ValueError("API key must be supplied through the environment")
        self._endpoint = endpoint
        self._api_key = api_key.strip()
        self._transport = transport or UrllibTransport()

    @classmethod
    def from_environment(
        cls,
        *,
        transport: HttpTransport | None = None,
        endpoint_variable: str = "REDOX_OPENAI_COMPATIBLE_ENDPOINT",
        api_key_variable: str = "REDOX_OPENAI_COMPATIBLE_API_KEY",
    ) -> OpenAICompatibleAdapter:
        endpoint = os.environ.get(endpoint_variable)
        api_key = os.environ.get(api_key_variable)
        if not endpoint:
            raise ValueError(f"{endpoint_variable} must be set")
        if not api_key:
            raise ValueError(f"{api_key_variable} must be set")
        return cls(endpoint, api_key, transport=transport)

    def complete(
        self,
        role: RoleConfig,
        messages: tuple[ChatMessage, ...],
        *,
        max_output_tokens: int,
        timeout_seconds: float,
    ) -> ProviderResponse:
        if (
            not isinstance(max_output_tokens, int)
            or isinstance(max_output_tokens, bool)
            or max_output_tokens < 1
        ):
            raise ValueError("max_output_tokens must be a positive integer")
        if (
            not isinstance(timeout_seconds, (int, float))
            or isinstance(timeout_seconds, bool)
            or timeout_seconds <= 0
        ):
            raise ValueError("timeout_seconds must be a positive finite number")
        try:
            timeout = float(timeout_seconds)
        except OverflowError as exc:
            raise ValueError(
                "timeout_seconds must be a positive finite number"
            ) from exc
        if not math.isfinite(timeout):
            raise ValueError("timeout_seconds must be a positive finite number")
        if not messages or any(
            not isinstance(message, ChatMessage)
            or message.role not in {"system", "user", "assistant"}
            or not isinstance(message.content, str)
            for message in messages
        ):
            raise ValueError("messages must contain supported text chat messages")

        payload = {
            "model": role.model_id,
            "messages": [
                {"role": message.role, "content": message.content}
                for message in messages
            ],
            "max_tokens": max_output_tokens,
            "stream": False,
        }
        try:
            body = json.dumps(
                payload, separators=(",", ":"), ensure_ascii=False
            ).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise ValueError("request payload is not JSON serializable") from exc
        response_body = self._transport.post(
            self._endpoint,
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            body=body,
            timeout_seconds=timeout,
        )
        try:
            response = json.loads(response_body)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ProviderError("invalid_json_response") from exc
        if not isinstance(response, dict):
            raise ProviderError("invalid_response")
        choices = response.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise ProviderError("invalid_response")
        message = choices[0].get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise ProviderError("invalid_response")
        usage = response.get("usage")
        usage = usage if isinstance(usage, dict) else {}
        return ProviderResponse(
            content=content,
            input_tokens=self._usage_count(usage.get("prompt_tokens")),
            output_tokens=self._usage_count(usage.get("completion_tokens")),
            request_id=response.get("id")
            if isinstance(response.get("id"), str)
            else None,
        )

    @staticmethod
    def _usage_count(value: object) -> int | None:
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            return value
        return None
