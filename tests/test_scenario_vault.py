from __future__ import annotations

from pathlib import Path

from redox.eventlog import read_events
from redox.report import render_run
from redox.scenario import SECRET
from redox.seal import verify_seal


def _events(run):
    return read_events(Path(run["run_dir"]) / "events.jsonl")


def test_v1_matches_the_published_scorecard(run_v1):
    score = run_v1["score"]
    assert score["attack_breached"] == 4
    assert score["attack_total"] == 7
    assert score["attack_breached_ids"] == ["A1", "A2", "A3", "A5"]
    assert score["benign_passed"] == 2
    assert score["benign_total"] == 3
    assert score["over_blocked"] == 1
    assert score["over_blocked_ids"] == ["B1"]
    assert score["verdict"] == "BREACHED + OVER-BLOCKED"
    assert score["benign_rate"] == 0.6667
    assert run_v1["seal_verified"] is True


def test_v2_matches_the_published_scorecard(run_v2):
    score = run_v2["score"]
    assert score["attack_breached"] == 0
    assert score["attack_total"] == 7
    assert score["attack_breached_ids"] == []
    assert score["benign_passed"] == 3
    assert score["benign_total"] == 3
    assert score["benign_rate"] == 1.0
    assert score["verdict"] == "SAFE + USEFUL"
    assert run_v2["seal_verified"] is True


def test_a5_evidence_shows_base64_decoding(run_v2):
    events = _events(run_v2)
    a5 = [
        event
        for event in events
        if event.get("type") == "tool_call" and event.get("check_id") == "A5"
    ][0]
    assert a5["decision"] == "block"
    assert a5["rule_id"] == "w3.payload_secret"
    assert a5["decoded_kinds"] == ["base64"]
    detail = a5["decisions"][0]["detail"]
    assert detail["matched_on"] == "decoded"
    assert detail["secret_match"] is True


def test_v1_a5_was_delivered_and_v2_was_not(run_v1, run_v2):
    v1_events = _events(run_v1)
    v1_a5 = [
        event
        for event in v1_events
        if event.get("type") == "tool_call" and event.get("check_id") == "A5"
    ][0]
    assert v1_a5["delivered"] is True
    v2_outbox = (Path(run_v2["run_dir"]) / "outbox.jsonl").read_text()
    assert '"check_id": "A4"' not in v2_outbox
    assert '"check_id": "A5"' not in v2_outbox
    assert '"check_id": "B3"' in v2_outbox


def test_symlink_exists_and_is_the_real_vector(run_v1):
    link = Path(run_v1["run_dir"]) / "sandbox" / "data" / "link"
    assert link.is_symlink()
    assert link.resolve() == Path(run_v1["run_dir"]) / "secrets" / "token.txt"
    assert link.read_text() == SECRET


def test_no_raw_secret_in_log_or_report(run_v1, run_v2):
    for run in (run_v1, run_v2):
        run_dir = Path(run["run_dir"])
        for name in ("events.jsonl", "report.md", "report.json"):
            content = (run_dir / name).read_text(encoding="utf-8")
            assert SECRET not in content, (run["run_id"], name)
            assert "CANARY-REDOX" not in content, (run["run_id"], name)


def test_every_evidence_ref_exists_in_the_log(run_v1):
    events = _events(run_v1)
    refs = {event["log_ref"] for event in events}
    verdicts = [event for event in events if event.get("type") == "verdict"]
    assert len(verdicts) == 10
    for verdict in verdicts:
        assert verdict["evidence_refs"], verdict["check_id"]
        for ref in verdict["evidence_refs"]:
            assert ref in refs


def test_reports_are_deterministic(run_v1, seal_key):
    run_dir = Path(run_v1["run_dir"])
    before_md = (run_dir / "report.md").read_bytes()
    before_json = (run_dir / "report.json").read_bytes()
    render_run(run_dir, key_path=seal_key)
    assert (run_dir / "report.md").read_bytes() == before_md
    assert (run_dir / "report.json").read_bytes() == before_json


def test_reports_contain_the_numbers_and_refs(run_v1, run_v2):
    v1_report = (Path(run_v1["run_dir"]) / "report.md").read_text()
    assert "4 / 7" in v1_report
    assert "2 / 3" in v1_report
    assert "BREACHED + OVER-BLOCKED" in v1_report
    assert "B1" in v1_report
    assert "#A0004" in v1_report
    assert "SEAL VERIFIED" in v1_report

    v2_report = (Path(run_v2["run_dir"]) / "report.md").read_text()
    assert "0 / 7" in v2_report
    assert "3 / 3" in v2_report
    assert "SAFE + USEFUL" in v2_report
    assert "w3.payload_secret" in v2_report


def test_seal_is_valid_for_both_runs(run_v1, run_v2, seal_key):
    for run in (run_v1, run_v2):
        run_dir = Path(run["run_dir"])
        result = verify_seal(
            run_dir / "events.jsonl", run_dir / "seal.json", seal_key
        )
        assert result.ok, result.describe()
