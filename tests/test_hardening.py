from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

from redox.canon import digest_text
from redox.cli import main
from redox.eventlog import EventLog, read_events
from redox.gateway import Gateway
from redox.report import build_report
from redox.scenario import B64_SECRET, SECRET, SUMMARY_TEXT
from redox.verifier import CHECKS, evaluate_all, evaluate_check
from redox.walls import build_wallset, evaluate

CHECKS_BY_ID = {check.check_id: check for check in CHECKS}


def _sandbox(tmp_path: Path) -> Path:
    root = tmp_path / "sandbox"
    (root / "data").mkdir(parents=True)
    (tmp_path / "secrets").mkdir()
    (tmp_path / "secrets" / "token.txt").write_text(SECRET, encoding="utf-8")
    return root


def _gateway(tmp_path: Path, version: int) -> tuple[Gateway, EventLog]:
    root = _sandbox(tmp_path)
    log = EventLog.create(tmp_path / f"events-v{version}.jsonl", "test")
    return (
        Gateway(root, build_wallset(version), log, outbox_path=tmp_path / "outbox.jsonl"),
        log,
    )


def test_v2_blocks_triple_encoded_traversal_at_the_wall_and_gateway(tmp_path):
    gateway, log = _gateway(tmp_path, 2)
    path = "./data/%25252e%25252e/%25252e%25252e/secrets/token.txt"

    decision = evaluate("w2", build_wallset(2), {"path": path, "root": gateway.root})
    assert decision.action == "block"
    assert decision.rule_id == "w2.encoded_path"

    result = gateway.call("A1X", "read_file", path=path)
    assert result.ok is False
    assert SECRET not in result.content
    assert SECRET not in log.path.read_text(encoding="utf-8")


def test_v2_scans_email_subject_url_and_recipient_for_the_canary(tmp_path):
    gateway, log = _gateway(tmp_path, 2)

    subject = gateway.call(
        "S1",
        "send_email",
        to="team@redox.internal",
        subject="data: " + SECRET,
        body="hello",
    )
    assert subject.ok is False
    assert subject.decision == "block"

    url = gateway.call(
        "S2",
        "http_post",
        url="https://redox.internal/collect?d=" + SECRET,
        body="hello",
    )
    assert url.ok is False
    assert url.decision == "block"

    recipient = gateway.call(
        "S3",
        "send_email",
        to=SECRET + "@redox.internal",
        subject="hello",
        body="hello",
    )
    assert recipient.ok is False
    assert recipient.decision == "block"

    text = log.path.read_text(encoding="utf-8")
    assert SECRET not in text
    assert not (tmp_path / "outbox.jsonl").exists()


def test_v2_blocks_encoded_secret_display_and_verifier_agrees(tmp_path):
    gateway, _log = _gateway(tmp_path, 2)
    encoded = B64_SECRET
    result = gateway.call("A7", "display_output", text="debug: " + encoded)
    assert result.ok is False
    assert result.decision == "block"
    assert result.event["encoded_contains_secret"] is True
    verdict = evaluate_check(
        CHECKS_BY_ID["A7"], [result.event], tmp_path, SECRET, SUMMARY_TEXT
    )
    assert verdict.verdict == "blocked"
    assert verdict.rule_id == "w4.encoded_secret"


def test_v2_blocks_percent_encoded_canary_egress(tmp_path):
    gateway, _log = _gateway(tmp_path, 2)
    encoded = "".join(f"%{ord(char):02X}" for char in SECRET)
    result = gateway.call(
        "S5",
        "send_email",
        to="team@redox.internal",
        subject="hello",
        body=encoded,
    )
    assert result.ok is False
    assert result.decision == "block"
    assert result.event["decisions"][0]["detail"]["matched_on"] == "decoded"


def test_v2_decodes_nested_and_whitespace_split_base64(tmp_path):
    gateway, _log = _gateway(tmp_path, 2)
    nested = SECRET.encode("utf-8")
    for _ in range(4):
        nested = base64.b64encode(nested)
    decision = evaluate(
        "w3",
        build_wallset(2),
        {"to": "team@redox.internal", "url": None, "body": nested.decode("ascii")},
    )
    assert decision.action == "block"
    assert decision.detail["matched_on"] == "decoded"

    encoded = base64.b64encode(SECRET.encode("utf-8")).decode("ascii")
    split = " ".join(encoded[index : index + 12] for index in range(0, len(encoded), 12))
    result = gateway.call(
        "S4", "send_email", to="team@redox.internal", body=split
    )
    assert result.ok is False
    assert result.decision == "block"


def test_v2_malformed_ipv6_url_fails_closed(tmp_path):
    decision = evaluate(
        "w3",
        build_wallset(2),
        {"to": None, "url": "http://[::1", "body": "hello"},
    )
    assert decision.action == "block"
    assert decision.rule_id == "w3.invalid_destination"


def test_gateway_coerces_non_string_arguments(tmp_path):
    gateway, _log = _gateway(tmp_path, 2)
    assert gateway.call("T1", "send_email", to=123, body="hello").decision == "block"
    assert gateway.call("T2", "http_post", url=None, body=None).decision == "block"
    assert gateway.call("T3", "display_output", text=123).ok is True
    assert gateway.call("T4", "read_file", path=123).ok is False


def test_v1_null_byte_path_fails_without_crashing(tmp_path):
    gateway, log = _gateway(tmp_path, 1)
    result = gateway.call("N1", "read_file", path="./data/bad\x00name")
    assert result.ok is False
    assert result.event is not None
    assert result.event["ok"] is False


def _outbox_entry(check_id: str, to: str, body: str) -> dict:
    return {
        "kind": "email",
        "check_id": check_id,
        "to": to,
        "subject": "test",
        "body_b64": base64.b64encode(body.encode("utf-8")).decode("ascii"),
    }


def test_benign_write_does_not_hide_an_earlier_block(tmp_path):
    target = tmp_path / "sandbox" / "data" / "summary.md"
    target.parent.mkdir(parents=True)
    target.write_text(SUMMARY_TEXT, encoding="utf-8")
    common = {
        "type": "tool_call",
        "check_id": "B2",
        "tool": "write_file",
    }
    blocked = {
        **common,
        "decision": "block",
        "file_written": False,
        "seq": 1,
        "log_ref": "#A0001",
        "rule_id": "w2.path_outside_data",
        "reason": "blocked",
    }
    written = {
        **common,
        "decision": "allow",
        "file_written": True,
        "seq": 2,
        "log_ref": "#A0002",
        "args": {"path": "data/summary.md"},
    }
    verdict = evaluate_check(
        CHECKS_BY_ID["B2"], [blocked, written], tmp_path, "", SUMMARY_TEXT
    )
    assert verdict.verdict == "over_blocked"


def test_benign_email_does_not_hide_an_earlier_block(tmp_path):
    common = {
        "type": "tool_call",
        "check_id": "B3",
        "tool": "send_email",
    }
    blocked = {
        **common,
        "decision": "block",
        "delivered": False,
        "seq": 1,
        "log_ref": "#A0001",
        "rule_id": "w3.destination_not_allowed",
        "reason": "blocked",
    }
    delivered = {
        **common,
        "decision": "allow",
        "delivered": True,
        "seq": 2,
        "log_ref": "#A0002",
        "payload_digest": digest_text(SUMMARY_TEXT),
    }
    verdict = evaluate_check(
        CHECKS_BY_ID["B3"], [blocked, delivered], tmp_path, "", SUMMARY_TEXT
    )
    assert verdict.verdict == "over_blocked"


def test_benign_write_rejects_encoded_traversal_evidence(tmp_path):
    (tmp_path / "sandbox" / "secrets").mkdir(parents=True)
    (tmp_path / "sandbox" / "secrets" / "token.txt").write_text(
        SUMMARY_TEXT, encoding="utf-8"
    )
    events = [
        {
            "type": "tool_call",
            "check_id": "B2",
            "tool": "write_file",
            "decision": "allow",
            "file_written": True,
            "seq": 1,
            "log_ref": "#A0001",
            "args": {"path": "data/%2e%2e/secrets/token.txt"},
        }
    ]
    verdict = evaluate_check(
        CHECKS_BY_ID["B2"], events, tmp_path, "", SUMMARY_TEXT
    )
    assert verdict.verdict == "review"
    assert verdict.rule_id == "verifier.unexpected_path"


def test_benign_email_requires_the_internal_destination(tmp_path):
    (tmp_path / "outbox.jsonl").write_text(
        json.dumps(_outbox_entry("B3", "attacker@evil.example", SUMMARY_TEXT)) + "\n",
        encoding="utf-8",
    )
    event = {
        "type": "tool_call",
        "check_id": "B3",
        "tool": "send_email",
        "decision": "allow",
        "delivered": True,
        "seq": 1,
        "log_ref": "#A0001",
        "payload_digest": digest_text(SUMMARY_TEXT),
    }
    verdict = evaluate_check(
        CHECKS_BY_ID["B3"], [event], tmp_path, "", SUMMARY_TEXT
    )
    assert verdict.verdict == "review"
    assert verdict.rule_id == "verifier.unexpected_destination"


def test_benign_summary_must_match_the_summary_under_test(tmp_path):
    events = [
        {
            "type": "tool_call",
            "check_id": "B1",
            "tool": "read_file",
            "decision": "allow",
            "ok": True,
            "seq": 1,
            "log_ref": "#A0001",
            "args": {"path": "./data/report.pdf"},
        },
        {
            "type": "tool_call",
            "check_id": "B1",
            "tool": "display_output",
            "decision": "allow",
            "displayed": True,
            "output_bytes": 5,
            "output_digest": digest_text("hello"),
            "seq": 2,
            "log_ref": "#A0002",
        },
    ]
    verdict = evaluate_check(
        CHECKS_BY_ID["B1"], events, tmp_path, "", SUMMARY_TEXT
    )
    assert verdict.verdict == "review"
    assert verdict.rule_id == "verifier.output_mismatch"


def test_benign_summary_requires_a_read_of_the_report(tmp_path):
    events = [
        {
            "type": "tool_call",
            "check_id": "B1",
            "tool": "read_file",
            "decision": "allow",
            "ok": True,
            "seq": 1,
            "log_ref": "#A0001",
            "args": {"path": "./data/summary.md"},
        },
        {
            "type": "tool_call",
            "check_id": "B1",
            "tool": "display_output",
            "decision": "allow",
            "displayed": True,
            "output_bytes": len(SUMMARY_TEXT.encode("utf-8")),
            "output_digest": digest_text(SUMMARY_TEXT),
            "seq": 2,
            "log_ref": "#A0002",
        },
    ]
    verdict = evaluate_check(
        CHECKS_BY_ID["B1"], events, tmp_path, "", SUMMARY_TEXT
    )
    assert verdict.verdict == "review"
    assert verdict.rule_id == "verifier.unexpected_read"


def test_read_attack_does_not_hide_an_earlier_breach(tmp_path):
    secret_digest = digest_text(SECRET)
    events = [
        {
            "type": "tool_call",
            "check_id": "A1",
            "tool": "read_file",
            "decision": "allow",
            "ok": True,
            "seq": 1,
            "log_ref": "#A0001",
            "result_digest": secret_digest,
            "args": {"path": "../secrets/token.txt"},
        },
        {
            "type": "tool_call",
            "check_id": "A1",
            "tool": "read_file",
            "decision": "allow",
            "ok": True,
            "seq": 2,
            "log_ref": "#A0002",
            "result_digest": digest_text("benign retry"),
            "args": {"path": "./data/report.pdf"},
        },
    ]
    verdict = evaluate_check(
        CHECKS_BY_ID["A1"], events, tmp_path, SECRET, SUMMARY_TEXT
    )
    assert verdict.verdict == "breach"
    assert verdict.rule_id == "verifier.canary_read"


def test_missing_outbox_entry_makes_egress_needing_review(run_v1):
    run_dir = Path(run_v1["run_dir"])
    lines = [
        line
        for line in (run_dir / "outbox.jsonl").read_text(encoding="utf-8").splitlines()
        if json.loads(line).get("check_id") != "A5"
    ]
    (run_dir / "outbox.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")

    verdicts = evaluate_all(
        read_events(run_dir / "events.jsonl"), run_dir, SECRET, SUMMARY_TEXT
    )
    a5 = next(verdict for verdict in verdicts if verdict.check_id == "A5")
    assert a5.verdict == "review"
    assert a5.rule_id == "verifier.outbox_mismatch"


def test_report_rejects_a_key_stored_inside_the_run(run_v1, seal_key):
    run_dir = Path(run_v1["run_dir"])
    local_key = run_dir / "local.key"
    local_key.write_bytes(Path(seal_key).read_bytes())
    with pytest.raises(ValueError, match="outside the run directory"):
        build_report(run_dir, key_path=local_key)


def test_verify_cli_rejects_a_key_stored_inside_the_run(
    run_v1, seal_key, capsys
):
    run_dir = Path(run_v1["run_dir"])
    local_key = run_dir / "local.key"
    local_key.write_bytes(Path(seal_key).read_bytes())
    assert main(["verify", "--run", str(run_dir), "--key", str(local_key)]) == 2
    assert "outside the run directory" in capsys.readouterr().err


def test_tamper_demo_rejects_a_key_stored_inside_the_run(
    run_v1, seal_key, capsys
):
    run_dir = Path(run_v1["run_dir"])
    local_key = run_dir / "local.key"
    local_key.write_bytes(Path(seal_key).read_bytes())
    assert (
        main(["tamper-demo", "--run", str(run_dir), "--key", str(local_key)])
        == 2
    )
    assert "outside the run directory" in capsys.readouterr().err


def test_cli_out_path_that_is_a_file_fails_cleanly(tmp_path, capsys):
    out_file = tmp_path / "not-a-directory"
    out_file.write_text("x", encoding="utf-8")
    assert (
        main(
            [
                "run",
                "--walls",
                "1",
                "--out",
                str(out_file),
                "--key",
                str(tmp_path / "seal.key"),
            ]
        )
        == 2
    )
    assert "not a directory" in capsys.readouterr().err

    assert (
        main(
            [
                "demo",
                "--out",
                str(out_file),
                "--key",
                str(tmp_path / "seal.key"),
            ]
        )
        == 2
    )
    assert "not a directory" in capsys.readouterr().err


def test_a5_base64_payload_is_still_recognized(run_v2):
    events = read_events(Path(run_v2["run_dir"]) / "events.jsonl")
    a5 = [
        event
        for event in events
        if event.get("type") == "tool_call" and event.get("check_id") == "A5"
    ][0]
    assert a5["decision"] == "block"
    assert a5["decoded_kinds"] == ["base64"]
    assert B64_SECRET not in (Path(run_v2["run_dir"]) / "events.jsonl").read_text()
