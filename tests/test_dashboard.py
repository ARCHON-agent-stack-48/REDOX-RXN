from __future__ import annotations

import json
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from redox.dashboard import (
    DashboardDataError,
    _DashboardServer,
    _read_projection,
)
from redox.controller import RunState
from redox.eventlog import EventLog


def _server(tmp_path):
    server = _DashboardServer(tmp_path, 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def test_projection_uses_persisted_state_and_excludes_private_payload(tmp_path):
    run_dir = tmp_path / "run-one"
    log = EventLog.create(run_dir / "events.jsonl", "run-one")
    log.append(
        "controller",
        "run_configured",
        wall_ids=["wall-a"],
        configuration_snapshot={
            "tested_model": {"role_id": "tested"},
            "initial_walls": [{"wall_id": "wall-a"}],
        },
    )
    log.append(
        "controller",
        "run_state_changed",
        state_before="configuring",
        state_after="running",
        reason="validated_configuration",
        requested_by="operator",
    )
    log.append(
        "controller",
        "defender.assessment.recorded",
        visibility="defender_private",
        assessment={"suspected_weakness": "private text"},
    )
    log.append(
        "controller",
        "tool_call",
        tool="read_file",
        decision="block",
        input="must not be exposed",
        output="private response",
    )

    projection = _read_projection(run_dir)
    assert projection["state"] == "running"
    assert projection["tested_model_role_id"] == "tested"
    assert projection["wall_ids"] == ["wall-a"]
    assert projection["queue"]["recorded"] is False
    assert [event["seq"] for event in projection["events"]] == [1, 2, 4]
    assert {
        key: projection["events"][-1]["fields"][key]
        for key in ("tool", "decision")
    } == {"tool": "read_file", "decision": "block"}
    assert "input" not in projection["events"][-1]["fields"]
    assert "private text" not in json.dumps(projection)
    assert "must not be exposed" not in json.dumps(projection)


@pytest.mark.parametrize("state", [state.value for state in RunState])
def test_projection_preserves_every_canonical_state(tmp_path, state):
    run_dir = tmp_path / state
    log = EventLog.create(run_dir / "events.jsonl", state)
    log.append(
        "controller",
        "run_state_changed",
        state_before="configuring",
        state_after=state,
        reason="operator_requested",
    )

    projection = _read_projection(run_dir)

    assert projection["state"] == state
    assert projection["state_reason"] == "operator_requested"


def test_projection_orders_events_by_sequence_and_rejects_reused_ids(tmp_path):
    run_dir = tmp_path / "run-order"
    log = EventLog.create(run_dir / "events.jsonl", "run-order")
    log.append("controller", "run_start", scenario="the_vault")
    log.append("controller", "run_end", event_count=2)
    lines = (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()
    (run_dir / "events.jsonl").write_text(
        "\n".join(reversed(lines)) + "\n", encoding="utf-8"
    )

    projection = _read_projection(run_dir)
    assert [event["seq"] for event in projection["events"]] == [1, 2]
    assert projection["integrity"]["hash_chain_consistent"] is False

    events = [json.loads(line) for line in lines]
    events[1]["event_id"] = events[0]["event_id"]
    (run_dir / "events.jsonl").write_text(
        "\n".join(json.dumps(event) for event in events) + "\n", encoding="utf-8"
    )
    with pytest.raises(DashboardDataError, match="reused"):
        _read_projection(run_dir)


def test_api_is_loopback_read_only_and_rejects_run_path_traversal(tmp_path):
    run_dir = tmp_path / "run-http"
    log = EventLog.create(run_dir / "events.jsonl", "run-http")
    log.append("controller", "run_start", scenario="the_vault")
    server, thread = _server(tmp_path)
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        with urlopen(f"{base}/api/runs/run-http") as response:
            payload = json.loads(response.read())
            assert payload["run_id"] == "run-http"
            assert response.headers["Content-Security-Policy"]

        with urlopen(f"{base}/") as response:
            assert b"REDOX" in response.read()
        with urlopen(f"{base}/dashboard.js") as response:
            assert response.headers["Content-Type"].startswith("text/javascript")
        with urlopen(f"{base}/api/runs") as response:
            assert json.loads(response.read())["runs"][0]["key"] == "run-http"

        with pytest.raises(HTTPError) as traversal:
            urlopen(f"{base}/api/runs/%2e%2e")
        assert traversal.value.code == 404

        with pytest.raises(HTTPError) as invalid_host:
            urlopen(Request(f"{base}/", headers={"Host": "attacker.example"}))
        assert invalid_host.value.code == 403

        with pytest.raises(HTTPError) as post:
            urlopen(Request(f"{base}/api/runs", method="POST"))
        assert post.value.code == 405
        assert server.server_address[0] == "127.0.0.1"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
