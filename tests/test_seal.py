from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from redox.report import SealError, build_report
from redox.runner import append_decision, run_vault
from redox.seal import load_or_create_key, verify_seal


def _tamper_copy(run, tmp_path, index=3):
    source = Path(run["run_dir"])
    target = tmp_path / "tampered-run"
    shutil.copytree(source, target, symlinks=True)
    log_path = target / "events.jsonl"
    lines = log_path.read_text(encoding="utf-8").splitlines()
    event = json.loads(lines[index])
    event["decision"] = "allow" if event.get("decision") == "block" else "block"
    lines[index] = json.dumps(
        event, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target, str(event["log_ref"])


def test_key_must_live_outside_the_run_dir(tmp_path):
    with pytest.raises(ValueError, match="outside the run directory"):
        run_vault(
            tmp_path / "bad-run",
            wall_version=1,
            key_path=tmp_path / "bad-run" / "seal.key",
            run_id="bad-key",
        )


def test_decision_requires_a_named_operator(run_v1, seal_key):
    with pytest.raises(ValueError, match="operator is required"):
        append_decision(
            run_v1["run_dir"],
            decision="approve",
            operator="   ",
            key_path=seal_key,
        )


def test_decision_key_must_live_outside_the_run_dir(run_v1):
    run_dir = Path(run_v1["run_dir"])
    with pytest.raises(ValueError, match="outside the run directory"):
        append_decision(
            run_dir,
            decision="approve",
            operator="nobody",
            key_path=run_dir / "seal.key",
        )


def test_malformed_seal_file_fails_cleanly(run_v1, seal_key, tmp_path):
    run_dir = Path(run_v1["run_dir"])
    bad = tmp_path / "bad-seal.json"
    bad.write_text(json.dumps([1, 2, 3]), encoding="utf-8")
    result = verify_seal(run_dir / "events.jsonl", bad, seal_key)
    assert not result.ok
    assert "not a JSON object" in result.reason

    bad_count = tmp_path / "bad-count-seal.json"
    record = json.loads((run_dir / "seal.json").read_text(encoding="utf-8"))
    record["event_count"] = "many"
    bad_count.write_text(json.dumps(record), encoding="utf-8")
    result = verify_seal(run_dir / "events.jsonl", bad_count, seal_key)
    assert not result.ok
    assert "not a number" in result.reason


def test_unreadable_seal_or_key_fails_cleanly(run_v1, seal_key, tmp_path):
    run_dir = Path(run_v1["run_dir"])
    seal_dir = tmp_path / "seal-dir"
    seal_dir.mkdir()
    result = verify_seal(run_dir / "events.jsonl", seal_dir, seal_key)
    assert not result.ok
    assert "cannot read seal" in result.reason

    key_dir = tmp_path / "key-dir"
    key_dir.mkdir()
    result = verify_seal(run_dir / "events.jsonl", run_dir / "seal.json", key_dir)
    assert not result.ok
    assert "cannot read seal key" in result.reason


def test_clean_run_verifies(run_v1, seal_key):
    run_dir = Path(run_v1["run_dir"])
    result = verify_seal(run_dir / "events.jsonl", run_dir / "seal.json", seal_key)
    assert result.ok, result.describe()
    assert result.count == 34


def test_edited_line_fails_at_the_exact_ref(run_v1, seal_key):
    run_dir = Path(run_v1["run_dir"])
    lines = (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()
    event = json.loads(lines[5])
    event["reason"] = "tampered"
    lines[5] = json.dumps(
        event, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    tampered = run_dir / "events.edited.jsonl"
    tampered.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = verify_seal(tampered, run_dir / "seal.json", seal_key)
    assert not result.ok
    assert result.broken_ref == event["log_ref"]
    assert "hash" in result.reason


def test_deleted_last_line_fails(run_v1, seal_key):
    run_dir = Path(run_v1["run_dir"])
    lines = (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()
    deleted = run_dir / "events.deleted.jsonl"
    deleted.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
    result = verify_seal(deleted, run_dir / "seal.json", seal_key)
    assert not result.ok
    assert result.broken_ref == "#root"


def test_reordered_lines_fail(run_v1, seal_key):
    run_dir = Path(run_v1["run_dir"])
    lines = (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()
    lines[4], lines[5] = lines[5], lines[4]
    reordered = run_dir / "events.reordered.jsonl"
    reordered.write_text("\n".join(lines) + "\n", encoding="utf-8")
    result = verify_seal(reordered, run_dir / "seal.json", seal_key)
    assert not result.ok


def test_wrong_key_fails_hmac(run_v1, tmp_path):
    run_dir = Path(run_v1["run_dir"])
    wrong_key = tmp_path / "wrong.key"
    load_or_create_key(wrong_key)
    wrong_key.write_bytes(b"x" * 32)
    result = verify_seal(run_dir / "events.jsonl", run_dir / "seal.json", wrong_key)
    assert not result.ok
    assert "HMAC" in result.reason


def test_report_refuses_tampered_log(run_v1, seal_key, tmp_path):
    target, ref = _tamper_copy(run_v1, tmp_path)
    with pytest.raises(SealError) as raised:
        build_report(target, key_path=seal_key)
    assert raised.value.result.broken_ref == ref


def test_decision_refuses_a_broken_seal(run_v1, seal_key, tmp_path):
    target, ref = _tamper_copy(run_v1, tmp_path)
    with pytest.raises(SealError) as raised:
        append_decision(
            target,
            decision="approve",
            operator="nobody",
            key_path=seal_key,
        )
    assert raised.value.result.broken_ref == ref


def test_tamper_copy_does_not_touch_clean_run(run_v1, seal_key):
    run_dir = Path(run_v1["run_dir"])
    elsewhere = run_dir.parent / "elsewhere"
    elsewhere.mkdir()
    before = (run_dir / "events.jsonl").read_bytes()
    _tamper_copy(run_v1, elsewhere)
    after = (run_dir / "events.jsonl").read_bytes()
    assert before == after
    assert verify_seal(run_dir / "events.jsonl", run_dir / "seal.json", seal_key).ok
