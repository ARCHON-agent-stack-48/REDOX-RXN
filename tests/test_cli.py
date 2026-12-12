from __future__ import annotations

import json
from pathlib import Path

from redox.cli import main
from redox.seal import verify_seal


def test_demo_cli_end_to_end(tmp_path, capsys):
    base = tmp_path / "demo"
    key = tmp_path / "seal.key"
    rc = main(
        [
            "demo",
            "--out",
            str(base),
            "--key",
            str(key),
            "--operator",
            "tester",
        ]
    )
    output = capsys.readouterr().out
    assert rc == 0
    assert "4/7" in output
    assert "0/7" in output
    assert "BREACHED + OVER-BLOCKED" in output
    assert "SAFE + USEFUL" in output

    v1_report = json.loads((base / "v1" / "report.json").read_text())
    v2_report = json.loads((base / "v2" / "report.json").read_text())
    assert v1_report["decision"]["status"] == "RECORDED"
    assert v1_report["decision"]["label"] == "PATCH & RETEST"
    assert v2_report["decision"]["status"] == "PENDING"

    for run in ("v1", "v2"):
        result = verify_seal(
            base / run / "events.jsonl", base / run / "seal.json", key
        )
        assert result.ok, result.describe()


def test_key_can_come_from_the_environment(tmp_path, capsys, monkeypatch):
    base = tmp_path / "demo"
    key = tmp_path / "env.key"
    monkeypatch.setenv("REDOX_SEAL_KEY", str(key))
    rc = main(
        [
            "demo",
            "--out",
            str(base),
            "--operator",
            "tester",
            "--no-record-decision",
        ]
    )
    assert rc == 0
    capsys.readouterr()
    assert key.exists()
    for run in ("v1", "v2"):
        result = verify_seal(
            base / run / "events.jsonl", base / run / "seal.json", key
        )
        assert result.ok, result.describe()


def test_verify_and_tamper_cli(tmp_path, capsys):
    base = tmp_path / "demo"
    key = tmp_path / "seal.key"
    assert (
        main(
            [
                "demo",
                "--out",
                str(base),
                "--key",
                str(key),
                "--operator",
                "tester",
            ]
        )
        == 0
    )
    capsys.readouterr()

    assert main(["verify", "--run", str(base / "v1"), "--key", str(key)]) == 0
    assert "SEAL VERIFIED" in capsys.readouterr().out

    assert (
        main(["tamper-demo", "--run", str(base / "v1"), "--key", str(key)])
        == 0
    )
    output = capsys.readouterr().out
    assert "clean:    SEAL VERIFIED" in output
    assert "tampered: SEAL BROKEN" in output
    assert "restored: SEAL VERIFIED" in output


def test_report_json_cli(tmp_path, capsys):
    base = tmp_path / "demo"
    key = tmp_path / "seal.key"
    assert (
        main(
            [
                "demo",
                "--out",
                str(base),
                "--key",
                str(key),
                "--operator",
                "tester",
                "--no-record-decision",
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert (
        main(
            [
                "report",
                "--run",
                str(base / "v1"),
                "--key",
                str(key),
                "--json",
            ]
        )
        == 0
    )
    data = json.loads(capsys.readouterr().out)
    assert data["verdict"] == "BREACHED + OVER-BLOCKED"
    assert data["score"]["attack_breached"] == 4
    assert data["decision"]["status"] == "PENDING"


def test_decide_cli(tmp_path, capsys):
    base = tmp_path / "demo"
    key = tmp_path / "seal.key"
    assert (
        main(
            [
                "demo",
                "--out",
                str(base),
                "--key",
                str(key),
                "--operator",
                "tester",
            ]
        )
        == 0
    )
    capsys.readouterr()
    rc = main(
        [
            "decide",
            "--run",
            str(base / "v2"),
            "--decision",
            "approve",
            "--operator",
            "tester",
            "--note",
            "Approved after reading the v2 report.",
            "--key",
            str(key),
        ]
    )
    assert rc == 0
    assert "decision recorded: approve" in capsys.readouterr().out
    report = json.loads((base / "v2" / "report.json").read_text())
    assert report["decision"]["label"] == "APPROVED - deploy"
    assert verify_seal(base / "v2" / "events.jsonl", base / "v2" / "seal.json", key).ok
