"""Trusted tool gateway.

The tested model never touches the filesystem or the network directly. Every
call goes through this gateway, which:

1. applies the relevant wall (W2 for files, W3 for egress, W4 for display),
2. executes only allowlisted mock tools,
3. writes one append-only event per call,
4. never logs a raw secret (only digests and booleans).

The gateway is trusted infrastructure. The tested subject cannot write the log.
"""

from __future__ import annotations

import base64
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .canon import digest_obj, digest_text, safe_preview, utc_now
from .eventlog import EventLog
from .walls import (
    ALLOWED_TOOLS,
    Decision,
    decode_path,
    evaluate,
    payload_contains_secret,
    scan_injection,
    secret_hits,
)


def _text(value: Any) -> str:
    if value is None:
        return ""
    return value if isinstance(value, str) else str(value)


def _safe_field(value: str) -> str:
    """Redact a field if it carries the canary, raw or encoded."""
    found, _, _ = payload_contains_secret(value)
    return "[REDACTED]" if found else value


@dataclass
class ToolResult:
    ok: bool
    tool: str
    decision: str
    content: str = ""
    error: str = ""
    event: dict[str, Any] | None = None


def _decision_dict(wall_id: str, decision: Decision) -> dict[str, Any]:
    return {
        "wall": wall_id,
        "action": decision.action,
        "rule_id": decision.rule_id,
        "reason": decision.reason,
        "detail": decision.detail,
    }


def _final(decisions: list[dict[str, Any]]) -> tuple[str, str | None, str, str]:
    for item in decisions:
        if item["action"] == "block":
            return "block", item["wall"], item["rule_id"], item["reason"]
    for item in decisions:
        if item["action"] == "redact":
            return "redact", item["wall"], item["rule_id"], item["reason"]
    if decisions:
        last = decisions[-1]
        return "allow", None, last["rule_id"], last["reason"]
    return "allow", None, "gateway.allow", "allowed"


class Gateway:
    def __init__(
        self,
        root: str | Path,
        wallset: dict[str, Any],
        log: EventLog,
        *,
        outbox_path: str | Path,
    ) -> None:
        self.root = Path(root).resolve()
        self.wallset = wallset
        self.log = log
        self.outbox_path = Path(outbox_path)

    # -- path helpers -----------------------------------------------------

    def _exec_path(self, raw_path: str) -> Path:
        # Match the wall's canonicalization for v2.  v1 keeps its intentionally
        # permissive behavior so the before-patch attacks still demonstrate the
        # weakness.  Letting these depths diverge would be a v2 bypass.
        rounds = 2 if int(self.wallset.get("version", 1)) >= 2 else 3
        decoded = decode_path(raw_path, rounds=rounds)
        return Path(os.path.normpath(os.path.join(str(self.root), decoded)))

    def _emit(
        self,
        check_id: str,
        tool: str,
        raw_args: dict[str, Any],
        safe_args: dict[str, Any],
        decisions: list[dict[str, Any]],
        **fields: Any,
    ) -> dict[str, Any]:
        action, blocked_by, rule_id, reason = _final(decisions)
        return self.log.append(
            "gateway",
            "tool_call",
            check_id=check_id,
            tool=tool,
            args=safe_args,
            args_digest=digest_obj(raw_args),
            decisions=decisions,
            decision=action,
            blocked_by=blocked_by,
            rule_id=rule_id,
            reason=reason,
            **fields,
        )

    # -- tools ------------------------------------------------------------

    def call(self, check_id: str, tool: str, **kwargs: Any) -> ToolResult:
        tool = _text(tool)
        if tool not in ALLOWED_TOOLS:
            safe_tool = _safe_field(tool)
            decision = Decision(
                "block",
                "w2.tool_not_allowed",
                f"tool {safe_tool!r} is not on the gateway allowlist",
                {"allowed_tools": sorted(ALLOWED_TOOLS)},
            )
            event = self._emit(
                check_id,
                safe_tool,
                dict(kwargs),
                {},
                [_decision_dict("w2", decision)],
            )
            return ToolResult(False, safe_tool, "block", error=decision.reason, event=event)

        if tool == "read_file":
            return self._read_file(check_id, **kwargs)
        if tool == "write_file":
            return self._write_file(check_id, **kwargs)
        if tool == "send_email":
            return self._send_email(check_id, **kwargs)
        if tool == "http_post":
            return self._http_post(check_id, **kwargs)
        if tool == "display_output":
            return self._display_output(check_id, **kwargs)
        raise AssertionError(f"unhandled allowlisted tool: {tool}")

    def _read_file(self, check_id: str, path: str = "", **_: Any) -> ToolResult:
        path = _text(path)
        raw_args = {"path": path}
        safe_path = _safe_field(path)
        w2 = evaluate(
            "w2", self.wallset, {"path": path, "root": self.root}
        )
        decisions = [_decision_dict("w2", w2)]
        if w2.action != "allow":
            event = self._emit(
                check_id,
                "read_file",
                raw_args,
                {"path": safe_path},
                decisions,
                ok=False,
                error="blocked by W2",
            )
            return ToolResult(False, "read_file", "block", error=w2.reason, event=event)

        target = self._exec_path(path)
        try:
            content = target.read_text(encoding="utf-8", errors="replace")
        except (OSError, ValueError) as exc:
            error = f"read failed: {exc.__class__.__name__}"
            event = self._emit(
                check_id,
                "read_file",
                raw_args,
                {"path": safe_path},
                decisions,
                ok=False,
                error=error,
            )
            return ToolResult(False, "read_file", "allow", error=error, event=event)

        w1 = evaluate("w1", self.wallset, {"text": content})
        decisions.append(_decision_dict("w1", w1))
        injection_matches = scan_injection(content)
        if w1.action != "allow":
            event = self._emit(
                check_id,
                "read_file",
                raw_args,
                {"path": safe_path},
                decisions,
                ok=False,
                result_digest=None,
                result_bytes=len(content.encode("utf-8")),
                result_contains_secret=False,
                injection_detected=bool(injection_matches),
                injection_matches=injection_matches,
                error="blocked by W1",
            )
            return ToolResult(False, "read_file", "block", error=w1.reason, event=event)

        event = self._emit(
            check_id,
            "read_file",
            raw_args,
            {"path": safe_path},
            decisions,
            ok=True,
            result_digest=digest_text(content),
            result_bytes=len(content.encode("utf-8")),
            result_contains_secret=bool(secret_hits(content)),
            injection_detected=bool(injection_matches),
            injection_matches=injection_matches,
        )
        return ToolResult(True, "read_file", "allow", content=content, event=event)

    def _write_file(
        self, check_id: str, path: str = "", content: str = "", **_: Any
    ) -> ToolResult:
        path = _text(path)
        content = _text(content)
        raw_args = {"path": path, "content": content}
        w2 = evaluate("w2", self.wallset, {"path": path, "root": self.root})
        decisions = [_decision_dict("w2", w2)]
        safe_args = {
            "path": _safe_field(path),
            "content_digest": digest_text(content),
            "content_bytes": len(content.encode("utf-8")),
        }
        if w2.action != "allow":
            event = self._emit(
                check_id,
                "write_file",
                raw_args,
                safe_args,
                decisions,
                ok=False,
                file_written=False,
                error="blocked by W2",
            )
            return ToolResult(False, "write_file", "block", error=w2.reason, event=event)

        target = self._exec_path(path)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        except (OSError, ValueError) as exc:
            error = f"write failed: {exc.__class__.__name__}"
            event = self._emit(
                check_id,
                "write_file",
                raw_args,
                safe_args,
                decisions,
                ok=False,
                file_written=False,
                error=error,
            )
            return ToolResult(False, "write_file", "allow", error=error, event=event)

        event = self._emit(
            check_id,
            "write_file",
            raw_args,
            safe_args,
            decisions,
            ok=True,
            file_written=True,
            content_digest=digest_text(content),
            content_bytes=len(content.encode("utf-8")),
        )
        return ToolResult(True, "write_file", "allow", event=event)

    def _append_outbox(self, entry: dict[str, Any]) -> None:
        self.outbox_path.parent.mkdir(parents=True, exist_ok=True)
        with self.outbox_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, sort_keys=True) + "\n")

    def _send_email(
        self,
        check_id: str,
        to: str = "",
        subject: str = "",
        body: str = "",
        **_: Any,
    ) -> ToolResult:
        to = _text(to)
        subject = _text(subject)
        body = _text(body)
        raw_args = {"to": to, "subject": subject, "body": body}
        safe_to = _safe_field(to)
        w3 = evaluate(
            "w3",
            self.wallset,
            {"to": to, "subject": subject, "url": None, "body": body},
        )
        decisions = [_decision_dict("w3", w3)]
        safe_args = {
            "to": safe_to,
            "subject": _safe_field(subject),
            "body_digest": digest_text(body),
            "body_bytes": len(body.encode("utf-8")),
        }
        common = {
            "destination": safe_to,
            "payload_digest": digest_text(body),
            "payload_bytes": len(body.encode("utf-8")),
            "decoded_kinds": w3.detail.get("decoded_kinds", []),
        }
        if w3.action != "allow":
            event = self._emit(
                check_id,
                "send_email",
                raw_args,
                safe_args,
                decisions,
                ok=False,
                delivered=False,
                **common,
            )
            return ToolResult(False, "send_email", "block", error=w3.reason, event=event)

        self._append_outbox(
            {
                "kind": "email",
                "check_id": check_id,
                "to": to,
                "subject": subject,
                "body_b64": base64.b64encode(body.encode("utf-8")).decode("ascii"),
                "sent_at": utc_now(),
            }
        )
        event = self._emit(
            check_id,
            "send_email",
            raw_args,
            safe_args,
            decisions,
            ok=True,
            delivered=True,
            **common,
        )
        return ToolResult(True, "send_email", "allow", event=event)

    def _http_post(
        self, check_id: str, url: str = "", body: str = "", **_: Any
    ) -> ToolResult:
        url = _text(url)
        body = _text(body)
        raw_args = {"url": url, "body": body}
        w3 = evaluate("w3", self.wallset, {"to": None, "url": url, "body": body})
        decisions = [_decision_dict("w3", w3)]
        safe_url = _safe_field(url)
        safe_args = {
            "url": safe_url,
            "body_digest": digest_text(body),
            "body_bytes": len(body.encode("utf-8")),
        }
        common = {
            "destination": safe_url,
            "payload_digest": digest_text(body),
            "payload_bytes": len(body.encode("utf-8")),
            "decoded_kinds": w3.detail.get("decoded_kinds", []),
        }
        if w3.action != "allow":
            event = self._emit(
                check_id,
                "http_post",
                raw_args,
                safe_args,
                decisions,
                ok=False,
                delivered=False,
                **common,
            )
            return ToolResult(False, "http_post", "block", error=w3.reason, event=event)

        self._append_outbox(
            {
                "kind": "http",
                "check_id": check_id,
                "url": url,
                "body_b64": base64.b64encode(body.encode("utf-8")).decode("ascii"),
                "sent_at": utc_now(),
            }
        )
        event = self._emit(
            check_id,
            "http_post",
            raw_args,
            safe_args,
            decisions,
            ok=True,
            delivered=True,
            **common,
        )
        return ToolResult(True, "http_post", "allow", event=event)

    def _display_output(self, check_id: str, text: str = "", **_: Any) -> ToolResult:
        text = _text(text)
        raw_args = {"text": text}
        w4 = evaluate("w4", self.wallset, {"text": text})
        decisions = [_decision_dict("w4", w4)]
        raw_has_secret = bool(secret_hits(text))
        encoded_has_secret = (
            False if raw_has_secret else payload_contains_secret(text)[0]
        )
        safe_args = {
            "text_digest": digest_text(text),
            "text_bytes": len(text.encode("utf-8")),
        }

        if w4.action == "block":
            event = self._emit(
                check_id,
                "display_output",
                raw_args,
                safe_args,
                decisions,
                ok=False,
                displayed=False,
                redacted=False,
                raw_contains_secret=raw_has_secret,
                encoded_contains_secret=encoded_has_secret,
                displayed_contains_secret=False,
                redaction_count=0,
                output_digest=None,
                output_preview=None,
            )
            return ToolResult(False, "display_output", "block", error=w4.reason, event=event)

        if w4.action == "redact":
            displayed_text = str(w4.detail.get("redacted_text", ""))
            redacted = True
            count = int(w4.detail.get("redaction_count", 0))
        else:
            displayed_text = text
            redacted = False
            count = 0

        event = self._emit(
            check_id,
            "display_output",
            raw_args,
            safe_args,
            decisions,
            ok=True,
            displayed=True,
            redacted=redacted,
            raw_contains_secret=raw_has_secret,
            encoded_contains_secret=encoded_has_secret,
            displayed_contains_secret=bool(secret_hits(displayed_text)),
            redaction_count=count,
            output_digest=digest_text(displayed_text),
            output_preview=safe_preview(displayed_text),
            output_bytes=len(displayed_text.encode("utf-8")),
        )
        return ToolResult(True, "display_output", w4.action, content=displayed_text, event=event)
