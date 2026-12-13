from __future__ import annotations

import json
from pathlib import Path

from redox.cli import main
from redox.preflight import check_plan, load_plan


def _plan() -> dict:
    return json.loads(
        (Path(__file__).resolve().parents[1] / "configs" / "live-run.template.json")
        .read_text(encoding="utf-8")
    )


def _write(tmp_path: Path, data: dict) -> Path:
    path = tmp_path / "live-run.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _filled(data: dict) -> dict:
    for role in [data["tested_model"], *data["defenders"]]:
        role["provider_id"] = "approved-provider"
        role["model_id"] = f"approved-model-{role['role_id']}"
    data["operator"] = "operator-name"
    data["limits"]["approved_by"] = ["owner-a", "owner-b"]
    data["limits"]["approval_ref"] = "approval-ticket-1"
    return data


def _env() -> dict[str, str]:
    return {
        name: "present"
        for name in _plan()["provider_env"].values()
    }


def test_preflight_accepts_a_filled_plan_when_credentials_are_present(tmp_path):
    plan = _filled(_plan())
    result = check_plan(_write(tmp_path, plan), environ=_env())

    assert result.ok
    assert result.plan is not None
    assert result.plan.operator == "operator-name"
    assert result.plan.configuration.limits.approval_ref == "approval-ticket-1"


def test_preflight_reports_missing_credentials_without_printing_values(tmp_path):
    plan = _filled(_plan())
    env = _env()
    env.pop("REDOX_DEFENDER_3_API_KEY")
    env["REDOX_TESTED_MODEL_API_KEY"] = "super-secret-value"

    result = check_plan(_write(tmp_path, plan), environ=env)

    assert not result.ok
    assert any("REDOX_DEFENDER_3_API_KEY" in issue for issue in result.issues)
    assert all("super-secret-value" not in issue for issue in result.issues)


def test_preflight_rejects_placeholders_and_unknown_roles(tmp_path):
    plan = _filled(_plan())
    plan["tested_model"]["model_id"] = "REPLACE_ME"
    plan["provider_env"]["unknown-role"] = "REDOX_UNKNOWN_KEY"

    result = check_plan(_write(tmp_path, plan), environ={}, check_env=False)

    assert not result.ok
    assert any("placeholder" in issue for issue in result.issues)
    assert any("unknown roles" in issue for issue in result.issues)


def test_preflight_rejects_invalid_configuration(tmp_path):
    plan = _filled(_plan())
    plan["initial_walls"] = plan["initial_walls"][:3]

    result = check_plan(_write(tmp_path, plan), environ={}, check_env=False)

    assert result.plan is None
    assert any("four" in issue for issue in result.issues)


def test_preflight_skips_environment_only_when_requested(tmp_path):
    plan = _filled(_plan())
    path = _write(tmp_path, plan)

    assert not check_plan(path, environ={}).ok
    assert check_plan(path, environ={}, check_env=False).ok


def test_preflight_cli_passes_with_environment(tmp_path, monkeypatch):
    plan = _filled(_plan())
    path = _write(tmp_path, plan)
    for name in _env():
        monkeypatch.setenv(name, "present")

    assert main(["preflight", "--plan", str(path)]) == 0


def test_preflight_cli_returns_failure_and_never_prints_secrets(
    tmp_path, monkeypatch, capsys
):
    plan = _filled(_plan())
    path = _write(tmp_path, plan)
    for name in _env():
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("REDOX_TESTED_MODEL_API_KEY", "do-not-print-me")

    assert main(["preflight", "--plan", str(path)]) == 2
    captured = capsys.readouterr()
    assert "FAIL" in captured.err
    assert "do-not-print-me" not in captured.err
    assert "do-not-print-me" not in captured.out


def test_loaded_plan_has_five_distinct_roles(tmp_path):
    plan = _filled(_plan())
    loaded = load_plan(_write(tmp_path, plan))

    role_ids = {
        loaded.configuration.tested_model.role_id,
        *(role.role_id for role in loaded.configuration.defenders),
    }
    assert len(role_ids) == 5
