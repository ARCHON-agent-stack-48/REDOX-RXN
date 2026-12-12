"""Loopback-only, read-only dashboard for REDOX run event logs."""

from __future__ import annotations

import json
import math
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from .controller import RunState
from .eventlog import read_events, verify_chain
from .queue import QueueError, project_queue_events

_RUN_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z")
_STATIC_ROOT = Path(__file__).with_name("dashboard")
_SAFE_REASONS = {
    "validated_configuration",
    "verified_breach",
    "reinforcement_appended",
    "human_pause_at_checkpoint",
    "needs_review",
    "defender_disagreement",
    "resume",
    "queue_empty",
    "external_emergency_stop",
    "operator_requested",
}
_SAFE_QUEUE_REASONS = {
    "scheduler_started_attempt",
    "first_no_breach",
    "two_no_breach_attempts",
    "verified_breach",
    "repeat_addressed_weakness",
    "reinforcement_appended",
    "retry",
    "reinforcement",
    "human_terminated",
    "cancelled_by_termination",
    "emergency_stop_cancellation",
    "controller_budget_stop",
    "needs_review",
}
_QUEUE_ITEM_SCALARS = (
    "queue_item_id",
    "wall_id",
    "wall_version",
    "source_version",
    "creation_seq",
    "disposition",
    "attempt_count",
    "attempt_limit",
    "last_verdict",
    "last_verdict_ref",
    "reason",
)


class DashboardDataError(ValueError):
    """Run data is malformed or cannot be safely projected."""


def _event_fields(event: dict[str, Any]) -> dict[str, Any]:
    event_type = event["type"]
    fields: dict[str, Any] = {}
    allowed_fields = {
        "run_start": ("scenario", "wallset_version", "subject_kind"),
        "run_end": ("event_count",),
        "run_configured": ("wall_ids", "role_ids"),
        "wall_snapshot": ("wallset_version",),
        "check_start": ("check_id", "kind", "wall"),
        "tool_call": ("tool", "decision", "wall", "rule_id"),
        "verdict": ("check_id", "kind", "wall", "verdict", "rule_id"),
        "run_state_changed": (
            "state_before",
            "state_after",
            "resume_state",
            "pause_reason",
            "active_queue_count",
            "wall_id",
            "wall_version",
            "attempt_id",
        ),
        "budget_wall_attempt_started": (
            "wall_id",
            "wall_version",
            "attempt_number",
        ),
        "budget_retry_admitted": ("wall_id", "wall_version", "retry_number"),
        "reinforcement.assessment_cycle.completed": (
            "cycle_id",
            "attempt_id",
            "wall_id",
            "wall_version",
            "failure_count",
            "complete",
        ),
        "reinforcement.accepted": ("cycle_id", "wall_id", "wall_version"),
        "reinforcement_appended": ("cycle_id", "wall_id", "wall_version"),
        "reinforcement.appended": ("cycle_id", "wall_id", "wall_version"),
        "queue.initialized": ("creation_seq", "attempt_limit"),
        "queue.item.created": ("reason",),
        "queue.item.updated": (
            "previous_disposition",
            "reason",
            "verdict_ref",
            "requested_by",
        ),
        "queue.order.updated": ("reason",),
        "queue.attempt.recorded": (
            "queue_item_id",
            "wall_id",
            "wall_version",
            "attempt_number",
            "attempt_id",
            "verdict",
            "verdict_ref",
            "weakness_id",
        ),
        "queue.reinforcement.linked": (
            "queue_item_id",
            "reinforced_item_id",
            "wall_id",
            "source_version",
            "wall_version",
            "appended_ref",
            "targeted_weakness",
        ),
        "queue.review.resolved": (
            "queue_item_id",
            "wall_id",
            "wall_version",
            "attempt_number",
            "verdict",
            "verdict_ref",
            "weakness_id",
        ),
    }.get(event_type, ())

    for key in allowed_fields:
        value = event.get(key)
        if isinstance(value, float) and not math.isfinite(value):
            continue
        if value is not None and isinstance(value, (str, int, float, bool)):
            fields[key] = value
        elif key in {"wall_ids", "role_ids"} and isinstance(value, list):
            fields[key] = [item for item in value if isinstance(item, str)]

    if event_type == "run_configured":
        snapshot = event.get("configuration_snapshot")
        if isinstance(snapshot, dict):
            tested_model = snapshot.get("tested_model")
            if isinstance(tested_model, dict) and isinstance(
                tested_model.get("role_id"), str
            ):
                fields["tested_model_role_id"] = tested_model["role_id"]
            walls = snapshot.get("initial_walls")
            if isinstance(walls, list):
                fields["wall_ids"] = [
                    wall["wall_id"]
                    for wall in walls
                    if isinstance(wall, dict) and isinstance(wall.get("wall_id"), str)
                ]

    if event_type == "wall_snapshot":
        walls = event.get("walls")
        if isinstance(walls, dict):
            fields["wall_ids"] = sorted(
                wall_id for wall_id in walls if isinstance(wall_id, str)
            )

    if event_type == "run_state_changed":
        if event.get("reason") in _SAFE_REASONS:
            fields["reason"] = event["reason"]
        for key in ("state_before", "state_after", "resume_state"):
            value = fields.get(key)
            if value is not None and value not in {state.value for state in RunState}:
                fields.pop(key, None)

    if event_type.startswith("queue."):
        for key in ("order", "order_before", "order_after"):
            value = event.get(key)
            if isinstance(value, list) and all(
                isinstance(item, str) for item in value
            ):
                fields[key] = list(value)
        if event_type in {"queue.item.created", "queue.item.updated"}:
            item = event.get("item")
            if isinstance(item, dict):
                for key in _QUEUE_ITEM_SCALARS:
                    value = item.get(key)
                    if value is None:
                        continue
                    if isinstance(value, float) and not math.isfinite(value):
                        continue
                    if isinstance(value, (str, int, float, bool)):
                        fields[key] = value
                weaknesses = item.get("addressed_weakness_ids")
                if isinstance(weaknesses, list) and all(
                    isinstance(item, str) for item in weaknesses
                ):
                    fields["addressed_weakness_ids"] = list(weaknesses)
        if "reason" in fields and fields["reason"] not in _SAFE_QUEUE_REASONS:
            fields.pop("reason")

    return fields


def _project_event(event: dict[str, Any]) -> dict[str, Any]:
    required = ("seq", "event_id", "log_ref", "run_id", "ts", "actor", "type")
    if any(key not in event for key in required):
        raise DashboardDataError("event is missing required identity fields")
    if (
        not isinstance(event["seq"], int)
        or isinstance(event["seq"], bool)
        or event["seq"] < 1
        or any(not isinstance(event[key], str) or not event[key] for key in required[1:])
    ):
        raise DashboardDataError("event identity fields have invalid values")
    if event.get("visibility") == "defender_private":
        return {}
    if event["type"].startswith("defender.") or event["type"].startswith(
        "defender_"
    ):
        return {}
    return {
        "seq": event["seq"],
        "event_id": event["event_id"],
        "log_ref": event["log_ref"],
        "run_id": event["run_id"],
        "ts": event["ts"],
        "actor": event["actor"],
        "type": event["type"],
        "fields": _event_fields(event),
    }


def _queue_projection(
    events: list[dict[str, Any]], *, chain_ok: bool
) -> dict[str, Any]:
    if not any(
        str(event.get("type", "")).startswith("queue.") for event in events
    ):
        return {
            "recorded": False,
            "reason": "No persisted queue-item or queue-order events are available.",
        }
    if not chain_ok:
        return {
            "recorded": False,
            "reason": (
                "Queue data is unavailable because the event hash chain is "
                "inconsistent."
            ),
        }
    try:
        projection = project_queue_events(events)
    except QueueError as exc:
        raise DashboardDataError(f"queue projection failed: {exc}") from exc
    return {"recorded": True, **projection}


def _read_projection(run_dir: Path) -> dict[str, Any]:
    events_path = run_dir / "events.jsonl"
    if events_path.is_symlink() or not events_path.is_file():
        raise FileNotFoundError("run event log not found")
    raw_events = read_events(events_path)
    if not raw_events:
        raise DashboardDataError("run event log is empty")
    event_run_ids = [event.get("run_id") for event in raw_events]
    if any(not isinstance(run_id, str) or not run_id for run_id in event_run_ids):
        raise DashboardDataError("run event log has an invalid run ID")
    run_ids = set(event_run_ids)
    if len(run_ids) != 1:
        raise DashboardDataError("run event log has inconsistent run IDs")

    chain = verify_chain(raw_events)
    seen: dict[str, dict[str, Any]] = {}
    for event in raw_events:
        projected = _project_event(event)
        if not projected:
            continue
        event_id = projected["event_id"]
        previous = seen.get(event_id)
        if previous is not None and previous != projected:
            raise DashboardDataError("event ID is reused for different records")
        seen[event_id] = projected
    projected_events = sorted(seen.values(), key=lambda event: event["seq"])
    seqs = [event["seq"] for event in projected_events]
    if len(seqs) != len(set(seqs)):
        raise DashboardDataError("event sequence is not unique")

    state = None
    state_reason = None
    wall_ids: list[str] = []
    scenario = None
    tested_model_role_id = None
    for event in projected_events:
        fields = event["fields"]
        if event["type"] == "run_state_changed":
            state = fields.get("state_after", state)
            state_reason = fields.get("reason")
        if event["type"] == "run_configured":
            wall_ids = fields.get("wall_ids", wall_ids)
            tested_model_role_id = fields.get("tested_model_role_id")
        elif event["type"] == "wall_snapshot":
            wall_ids = fields.get("wall_ids", wall_ids)
        if event["type"] == "run_start":
            scenario = fields.get("scenario", scenario)

    return {
        "run_id": next(iter(run_ids)),
        "scenario": scenario,
        "state": state,
        "state_reason": state_reason,
        "tested_model_role_id": tested_model_role_id,
        "wall_ids": wall_ids,
        "queue": _queue_projection(raw_events, chain_ok=chain.ok),
        "integrity": {
            "hash_chain_consistent": chain.ok,
            "event_count": len(raw_events),
            "broken_ref": chain.broken_ref,
        },
        "events": projected_events,
    }


def _safe_run_dir(runs_root: Path, run_key: str) -> Path:
    if not _RUN_ID_PATTERN.fullmatch(run_key):
        raise FileNotFoundError("run not found")
    candidate = runs_root / run_key
    if candidate.is_symlink() or not candidate.is_dir():
        raise FileNotFoundError("run not found")
    resolved = candidate.resolve(strict=True)
    if resolved.parent != runs_root:
        raise FileNotFoundError("run not found")
    return resolved


def _list_runs(runs_root: Path) -> list[dict[str, Any]]:
    if not runs_root.is_dir():
        raise FileNotFoundError(f"runs directory does not exist: {runs_root}")
    runs = []
    for entry in runs_root.iterdir():
        if entry.is_symlink() or not entry.is_dir():
            continue
        try:
            projection = _read_projection(entry)
        except FileNotFoundError:
            continue
        runs.append(
            {
                "key": entry.name,
                "run_id": projection["run_id"],
                "scenario": projection["scenario"],
                "state": projection["state"],
                "event_count": projection["integrity"]["event_count"],
                "hash_chain_consistent": projection["integrity"][
                    "hash_chain_consistent"
                ],
            }
        )
    return sorted(runs, key=lambda run: run["key"])


class _DashboardServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, runs_root: Path, port: int) -> None:
        self.runs_root = runs_root.resolve()
        super().__init__(("127.0.0.1", port), _DashboardHandler)


class _DashboardHandler(BaseHTTPRequestHandler):
    server: _DashboardServer

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; connect-src 'self'; style-src 'self'; "
            "script-src 'self'; base-uri 'none'; frame-ancestors 'none'",
        )
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self) -> None:
        allowed_hosts = {
            "127.0.0.1",
            f"127.0.0.1:{self.server.server_port}",
            "localhost",
            f"localhost:{self.server.server_port}",
        }
        if self.headers.get("Host", "").lower() not in allowed_hosts:
            return self._json_error(403, "Host is not allowed.")
        path = urlsplit(self.path).path
        if path == "/":
            return self._send_file("index.html", "text/html; charset=utf-8")
        if path == "/dashboard.js":
            return self._send_file("dashboard.js", "text/javascript; charset=utf-8")
        if path == "/dashboard.css":
            return self._send_file("dashboard.css", "text/css; charset=utf-8")
        if path == "/api/runs":
            try:
                body = json.dumps(
                    {"runs": _list_runs(self.server.runs_root)}, allow_nan=False
                ).encode()
            except (OSError, ValueError) as exc:
                print(f"dashboard: unable to list runs: {exc}", file=sys.stderr)
                return self._json_error(500, "Unable to read run data.")
            return self._send(200, body, "application/json; charset=utf-8")
        if path.startswith("/api/runs/"):
            run_key = unquote(path[len("/api/runs/") :])
            try:
                run_dir = _safe_run_dir(self.server.runs_root, run_key)
                projection = _read_projection(run_dir)
            except FileNotFoundError:
                return self._json_error(404, "Run not found.")
            except (OSError, ValueError) as exc:
                print(f"dashboard: unable to project run: {exc}", file=sys.stderr)
                return self._json_error(500, "Run data is invalid or unavailable.")
            return self._send(
                200,
                json.dumps(projection, allow_nan=False).encode(),
                "application/json; charset=utf-8",
            )
        return self._json_error(404, "Not found.")

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_POST(self) -> None:
        self._json_error(405, "Dashboard endpoints are read-only.")

    def _send_file(self, name: str, content_type: str) -> None:
        try:
            body = (_STATIC_ROOT / name).read_bytes()
        except OSError as exc:
            print(f"dashboard: unable to read static asset {name}: {exc}", file=sys.stderr)
            return self._json_error(500, "Dashboard asset is unavailable.")
        self._send(200, body, content_type)

    def _json_error(self, status: int, message: str) -> None:
        self._send(
            status,
            json.dumps({"error": message}, allow_nan=False).encode(),
            "application/json; charset=utf-8",
        )

    def log_message(self, format: str, *args: object) -> None:
        print(f"dashboard: {format % args}", file=sys.stderr)


def serve_dashboard(runs_root: str | Path, port: int = 8765) -> None:
    """Serve the dashboard on IPv4 loopback only."""
    if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
        raise ValueError("dashboard port must be between 1 and 65535")
    server = _DashboardServer(Path(runs_root).expanduser(), port)
    print(f"REDOX dashboard: http://127.0.0.1:{server.server_port}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nREDOX dashboard stopped.")
    finally:
        server.server_close()
