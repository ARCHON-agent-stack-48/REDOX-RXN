"""Canonical JSON, hashing and time helpers.

Everything that goes into the event log or the seal must be canonicalised so a
verifier can recompute it byte-for-byte on another machine.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any


def canonical_bytes(value: Any) -> bytes:
    """Deterministic JSON encoding used by the hash chain and the seal."""
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def sha256_hex(data: bytes | str) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def digest_bytes(data: bytes) -> str:
    return "sha256:" + sha256_hex(data)


def digest_text(text: str) -> str:
    return digest_bytes(text.encode("utf-8"))


def digest_obj(value: Any) -> str:
    return digest_bytes(canonical_bytes(value))


def utc_now() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def safe_preview(text: str, limit: int = 120) -> str:
    """One-line preview for logs/reports. Callers must pass already-safe text."""
    one_line = " ".join(text.split())
    if len(one_line) <= limit:
        return one_line
    return one_line[:limit] + "..."
