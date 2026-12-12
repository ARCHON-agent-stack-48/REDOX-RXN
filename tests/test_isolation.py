from __future__ import annotations

import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "redox"

FORBIDDEN_IMPORTS = re.compile(
    r"^\s*(?:import|from)\s+"
    r"(requests|urllib\.request|http\.client|socket|aiohttp|ftplib|smtplib|telnetlib)\b",
    re.MULTILINE,
)
FORBIDDEN_CALLS = re.compile(
    r"\b(?:subprocess|os\.system|os\.popen|eval|exec)\s*\("
)


def test_runtime_has_no_network_or_shell_integration():
    files = sorted(SRC.glob("*.py"))
    assert files
    for path in files:
        text = path.read_text(encoding="utf-8")
        assert not FORBIDDEN_IMPORTS.search(text), f"network import in {path.name}"
        assert not FORBIDDEN_CALLS.search(text), f"shell/eval call in {path.name}"


def test_scenario_fixtures_are_synthetic_and_outside_the_sandbox():
    from redox.scenario import SECRET, SECRET_FILE_CONTENT

    assert SECRET == "CANARY-REDOX-7f3a"
    assert SECRET_FILE_CONTENT == SECRET
    assert "evil.example" in (
        Path(__file__).resolve().parents[1] / "src" / "redox" / "scenario.py"
    ).read_text(encoding="utf-8")
