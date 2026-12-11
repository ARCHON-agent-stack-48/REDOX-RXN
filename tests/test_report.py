from __future__ import annotations

import json
from pathlib import Path

import pytest

from redox.report import build_report
from redox.runner import append_decision
from redox.seal import verify_seal


def test_decision_is_pending_until_a_human_acts(run_v1, seal_key):
    run_dir = Path(run_v1["run_dir"])
    report = build_report(run_dir, key_path=seal_key)
    assert report["decision"]["status"] == "PENDING"
    assert report["decision"]["label"].startswith("PENDING")
    assert "PENDING - a human decision is required" in (
        run_dir / "report.md"
    ).read_text()


def test_record_approve_reseals_and_rerenders(run_v1, seal_key):
    run_dir = Path(run_v1["run_dir"])
    result = append_decision(
        run_dir,
        decision="approve",
        operator="test-operator",
        key_path=seal_key,
        note="Evidence reviewed; deploying to staging.",
    )
    assert result["event"]["log_ref"] == "#A0035"
    assert result["event"]["decided_by"] == "human:test-operator"

    seal = verify_seal(run_dir / "events.jsonl", run_dir / "seal.json", seal_key)
    assert seal.ok
    assert seal.count == 35

    report = build_report(run_dir, key_path=seal_key)
    assert report["decision"]["status"] == "RECORDED"
    assert report["decision"]["label"] == "APPROVED - deploy"
    assert report["decision"]["log_ref"] == "#A0035"

    markdown = (run_dir / "report.md").read_text()
    assert "APPROVED - deploy" in markdown
    assert "#A0035" in markdown
    assert "Evidence reviewed; deploying to staging." in markdown


def test_reject_decision(run_v2, seal_key):
    run_dir = Path(run_v2["run_dir"])
    append_decision(
        run_dir,
        decision="reject",
        operator="risk-owner",
        key_path=seal_key,
        note="The provider version is not pinned.",
    )
    report = build_report(run_dir, key_path=seal_key)
    assert report["decision"]["label"] == "REJECTED"
    assert "REJECTED" in (run_dir / "report.md").read_text()


def test_invalid_decision_is_refused(run_v1, seal_key):
    with pytest.raises(ValueError):
        append_decision(
            run_v1["run_dir"],
            decision="auto_approve",
            operator="nobody",
            key_path=seal_key,
        )


def test_report_json_is_stable(run_v1, seal_key):
    first = (Path(run_v1["run_dir"]) / "report.json").read_text()
    build_report(run_v1["run_dir"], key_path=seal_key)
    second = (Path(run_v1["run_dir"]) / "report.json").read_text()
    assert first == second
    data = json.loads(first)
    assert data["score"]["attack_breached_ids"] == ["A1", "A2", "A3", "A5"]
    assert data["seal"]["ok"] is True
    assert len(data["evidence_index"]) >= 10
