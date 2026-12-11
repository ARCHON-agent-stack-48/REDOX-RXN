"""Append-only JSONL event log with a SHA-256 hash chain.

The chain is:
    hash_n = sha256(prev_hash_n + canonical_json(event_without_hash))

`prev_hash` is stored inside the event, so editing, deleting or reordering a
line breaks the chain at a specific ``log_ref``. The seal (seal.py) stores the
final root outside the sandbox.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from .canon import canonical_bytes, sha256_hex, utc_now

GENESIS = "0" * 64


class LogParseError(ValueError):
    pass


@dataclass(frozen=True)
class ChainResult:
    ok: bool
    root: str
    count: int
    broken_ref: str | None = None
    reason: str = ""

    def describe(self) -> str:
        if self.ok:
            return f"SEAL VERIFIED - root={self.root} events={self.count}"
        return f"SEAL BROKEN - {self.broken_ref}: {self.reason}"


def read_events(path: str | Path) -> list[dict[str, Any]]:
    path = Path(path)
    events: list[dict[str, Any]] = []
    if not path.exists():
        raise FileNotFoundError(f"event log not found: {path}")
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise LogParseError(f"line {line_no}: {exc}") from exc
        if not isinstance(value, dict):
            raise LogParseError(f"line {line_no}: event is not a JSON object")
        events.append(value)
    return events


def event_body(event: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in event.items() if key != "hash"}


def event_hash(prev_hash: str, event: dict[str, Any]) -> str:
    return sha256_hex(prev_hash.encode("utf-8") + canonical_bytes(event_body(event)))


def verify_chain(events: Iterable[dict[str, Any]]) -> ChainResult:
    prev = GENESIS
    count = 0
    for index, event in enumerate(events, 1):
        count = index
        ref = str(event.get("log_ref") or f"#A{index:04d}")
        stored = event.get("hash")
        if event.get("prev_hash") != prev:
            return ChainResult(
                False,
                prev,
                count - 1,
                ref,
                "prev_hash does not match the previous event",
            )
        if not isinstance(stored, str):
            return ChainResult(False, prev, count - 1, ref, "event has no hash")
        calculated = event_hash(prev, event)
        if calculated != stored:
            return ChainResult(
                False,
                prev,
                count - 1,
                ref,
                "event hash does not match its content",
            )
        prev = stored
    return ChainResult(True, prev, count)


def verify_log(path: str | Path) -> ChainResult:
    try:
        return verify_chain(read_events(path))
    except LogParseError as exc:
        return ChainResult(False, "", 0, "#A0000", f"log is not valid JSONL: {exc}")


class EventLog:
    """Append-only writer. One writer per run (the controller)."""

    def __init__(
        self,
        path: str | Path,
        run_id: str,
        *,
        start_seq: int = 0,
        prev_hash: str = GENESIS,
    ) -> None:
        self.path = Path(path)
        self.run_id = run_id
        self._seq = start_seq
        self._prev = prev_hash

    @classmethod
    def create(cls, path: str | Path, run_id: str) -> "EventLog":
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")
        return cls(path, run_id)

    @classmethod
    def open(cls, path: str | Path, run_id: str) -> "EventLog":
        events = read_events(path)
        if not events:
            return cls(path, run_id)
        chain = verify_chain(events)
        if not chain.ok:
            raise ValueError(f"cannot append to a broken log: {chain.describe()}")
        last = events[-1]
        return cls(
            path,
            run_id,
            start_seq=int(last["seq"]),
            prev_hash=str(last["hash"]),
        )

    @property
    def seq(self) -> int:
        return self._seq

    def append(self, actor: str, event_type: str, **fields: Any) -> dict[str, Any]:
        self._seq += 1
        seq = self._seq
        event: dict[str, Any] = {
            "seq": seq,
            "event_id": f"evt_{seq:04d}",
            "log_ref": f"#A{seq:04d}",
            "run_id": self.run_id,
            "ts": utc_now(),
            "actor": actor,
            "type": event_type,
            **fields,
            "prev_hash": self._prev,
        }
        event["hash"] = event_hash(self._prev, event)
        self._prev = event["hash"]
        line = json.dumps(
            event, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
        return event
