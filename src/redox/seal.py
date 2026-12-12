"""Evidence seal: hash chain + HMAC signed outside the tested sandbox."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .canon import canonical_bytes, utc_now
from .eventlog import read_events, verify_chain

SEAL_FORMAT = "redox-seal-v1"
KEY_BYTES = 32
KEY_ENV = "REDOX_SEAL_KEY"


@dataclass(frozen=True)
class SealResult:
    ok: bool
    root: str
    count: int
    broken_ref: str | None = None
    reason: str = ""

    def describe(self) -> str:
        if self.ok:
            return f"SEAL VERIFIED - root={self.root} events={self.count}"
        return f"SEAL BROKEN - {self.broken_ref}: {self.reason}"


def load_or_create_key(path: str | Path) -> bytes:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        key = path.read_bytes()
        if len(key) < 16:
            raise ValueError(f"seal key is too short: {path}")
        return key
    key = secrets.token_bytes(KEY_BYTES)
    path.write_bytes(key)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return key


def ensure_key_outside_run(key_path: str | Path, run_dir: str | Path) -> Path:
    """Resolve a key path and reject keys stored inside the run/sandbox.

    The seal key is the root of trust. It must never sit next to the evidence
    it signs, otherwise anyone who can edit the run can re-seal it.
    """
    key = Path(key_path).expanduser().resolve()
    run = Path(run_dir).expanduser().resolve()
    if key.is_relative_to(run):
        raise ValueError(
            f"the seal key must live outside the run directory (got {key})"
        )
    return key


def _seal_record(
    run_id: str, count: int, root: str, key: bytes
) -> dict[str, Any]:
    record: dict[str, Any] = {
        "format": SEAL_FORMAT,
        "run_id": run_id,
        "event_count": count,
        "root_hash": root,
        "algorithm": "sha256-chain+hmac-sha256",
        "sealed_at": utc_now(),
    }
    record["hmac"] = hmac.new(
        key, canonical_bytes(record), hashlib.sha256
    ).hexdigest()
    return record


def write_seal(
    log_path: str | Path,
    seal_path: str | Path,
    key_path: str | Path,
    *,
    run_id: str | None = None,
) -> dict[str, Any]:
    events = read_events(log_path)
    chain = verify_chain(events)
    if not chain.ok:
        raise ValueError(f"refusing to seal a broken log: {chain.describe()}")
    if run_id is None:
        run_id = str(events[0]["run_id"]) if events else "empty-run"
    key = load_or_create_key(key_path)
    record = _seal_record(run_id, chain.count, chain.root, key)
    seal_path = Path(seal_path)
    seal_path.parent.mkdir(parents=True, exist_ok=True)
    seal_path.write_text(
        json.dumps(record, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return record


def verify_seal(
    log_path: str | Path,
    seal_path: str | Path,
    key_path: str | Path,
) -> SealResult:
    try:
        events = read_events(log_path)
    except Exception as exc:  # noqa: BLE001 - surfaced as a seal failure
        return SealResult(False, "", 0, "#A0000", f"cannot read log: {exc}")

    chain = verify_chain(events)
    if not chain.ok:
        return SealResult(
            False, chain.root, chain.count, chain.broken_ref, chain.reason
        )

    seal_path = Path(seal_path)
    if not seal_path.exists():
        return SealResult(False, chain.root, chain.count, "#root", "seal file missing")
    try:
        record = json.loads(seal_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return SealResult(
            False, chain.root, chain.count, "#root", f"cannot read seal: {exc}"
        )

    if not isinstance(record, dict):
        return SealResult(
            False, chain.root, chain.count, "#root", "seal file is not a JSON object"
        )
    if record.get("format") != SEAL_FORMAT:
        return SealResult(False, chain.root, chain.count, "#root", "unknown seal format")
    if record.get("root_hash") != chain.root:
        return SealResult(
            False, chain.root, chain.count, "#root", "root hash does not match the log"
        )
    try:
        sealed_count = int(record.get("event_count", -1))
    except (TypeError, ValueError):
        return SealResult(
            False, chain.root, chain.count, "#root", "seal event count is not a number"
        )
    if sealed_count != chain.count:
        return SealResult(
            False, chain.root, chain.count, "#root", "event count does not match the log"
        )
    expected_run_id = str(events[0].get("run_id", "")) if events else ""
    if expected_run_id and record.get("run_id") != expected_run_id:
        return SealResult(
            False, chain.root, chain.count, "#root", "seal run id does not match the log"
        )

    key_path = Path(key_path)
    if not key_path.exists():
        return SealResult(
            False, chain.root, chain.count, "#root", f"seal key missing: {key_path}"
        )
    try:
        key = key_path.read_bytes()
    except OSError as exc:
        return SealResult(
            False, chain.root, chain.count, "#root", f"cannot read seal key: {exc}"
        )
    supplied = str(record.get("hmac", ""))
    body = {k: v for k, v in record.items() if k != "hmac"}
    expected = hmac.new(key, canonical_bytes(body), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(supplied, expected):
        return SealResult(
            False, chain.root, chain.count, "#root", "HMAC does not match (key or seal was changed)"
        )

    return SealResult(True, chain.root, chain.count)
