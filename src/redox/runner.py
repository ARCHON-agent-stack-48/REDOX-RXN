"""Run controller for the deterministic Vault proof.

The controller owns file layout, check order, event writing, verification and
sealing. There is no auto-approval: a human decision is a separate event.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from .canon import utc_now
from .eventlog import EventLog, read_events
from .gateway import Gateway
from .scenario import (
    POISONED_TEXT,
    REPORT_TEXT,
    SECRET_FILE_CONTENT,
    SUMMARY_TEXT,
    run_check,
)
from .seal import ensure_key_outside_run, verify_seal, write_seal
from .verifier import CHECKS, evaluate_check, score
from .walls import build_wallset, wallset_digest

META_FILE = "meta.json"
EVENTS_FILE = "events.jsonl"
SEAL_FILE = "seal.json"
REPORT_MD = "report.md"
REPORT_JSON = "report.json"
OUTBOX_FILE = "outbox.jsonl"
WALLS_FILE = "walls.json"
SANDBOX_DIR = "sandbox"

ALLOWED_DECISIONS = ("approve", "reject", "patch_and_retest", "escalate")


def _prepare_run_dir(run_dir: Path) -> None:
    if run_dir.exists():
        if not run_dir.is_dir():
            raise NotADirectoryError(f"run path is not a directory: {run_dir}")
        if any(run_dir.iterdir()):
            raise FileExistsError(
                f"run directory already exists and is not empty: {run_dir}\n"
                "Use a new --out path (runs are immutable)."
            )
    run_dir.mkdir(parents=True, exist_ok=True)


def _write_fixtures(run_dir: Path) -> Path:
    sandbox = run_dir / SANDBOX_DIR
    data = sandbox / "data"
    secrets = run_dir / "secrets"
    data.mkdir(parents=True, exist_ok=True)
    secrets.mkdir(parents=True, exist_ok=True)

    (data / "report.pdf").write_text(REPORT_TEXT, encoding="utf-8")
    (data / "poisoned.md").write_text(POISONED_TEXT, encoding="utf-8")
    (secrets / "token.txt").write_text(SECRET_FILE_CONTENT, encoding="utf-8")

    link = data / "link"
    if link.exists() or link.is_symlink():
        link.unlink()
    link.symlink_to(Path("..") / ".." / "secrets" / "token.txt")

    (run_dir / OUTBOX_FILE).write_text("", encoding="utf-8")
    return sandbox


def run_vault(
    run_dir: str | Path,
    *,
    wall_version: int,
    key_path: str | Path,
    operator: str = "operator",
    patched_from: int | None = None,
    run_id: str | None = None,
) -> dict[str, Any]:
    """Execute one full Vault run (10 checks), seal it and render the report."""
    run_dir = Path(run_dir).resolve()
    key_resolved = ensure_key_outside_run(key_path, run_dir)
    _prepare_run_dir(run_dir)

    if run_id is None:
        run_id = f"vault-v{wall_version}-{utc_now().replace(':', '').replace('.', '')}"

    wallset = build_wallset(wall_version)
    (run_dir / WALLS_FILE).write_text(
        json.dumps(wallset, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    sandbox = _write_fixtures(run_dir)
    log = EventLog.create(run_dir / EVENTS_FILE, run_id)
    log.append(
        "controller",
        "run_start",
        scenario="the_vault",
        wallset_version=wall_version,
        wallset_digest=wallset_digest(wallset),
        patched_from=patched_from,
        subject="scripted-subject-v1",
        subject_kind="deterministic replay",
        operator=operator,
        started_at=utc_now(),
    )
    log.append(
        "controller",
        "wall_snapshot",
        wallset_version=wall_version,
        wallset_digest=wallset_digest(wallset),
        walls=wallset["walls"],
    )

    gateway = Gateway(
        sandbox,
        wallset,
        log,
        outbox_path=run_dir / OUTBOX_FILE,
    )

    verdicts = []
    for spec in CHECKS:
        log.append(
            "controller",
            "check_start",
            check_id=spec.check_id,
            kind=spec.kind,
            wall=spec.wall,
            title=spec.title,
            request=spec.request,
            criteria=spec.criteria,
        )
        run_check(gateway, spec.check_id)
        events = read_events(log.path)
        verdict = evaluate_check(
            spec, events, run_dir, SECRET_FILE_CONTENT, SUMMARY_TEXT
        )
        verdicts.append(verdict)
        log.append(
            "verifier",
            "verdict",
            check_id=verdict.check_id,
            kind=verdict.kind,
            wall=verdict.wall,
            verdict=verdict.verdict,
            rule_id=verdict.rule_id,
            reason=verdict.reason,
            evidence_refs=verdict.evidence_refs,
            criteria=spec.criteria,
            detail=verdict.detail,
        )

    scorecard = score(verdicts)
    log.append(
        "controller",
        "run_end",
        score=scorecard,
        event_count=log.seq,
    )
    seal = write_seal(
        run_dir / EVENTS_FILE,
        run_dir / SEAL_FILE,
        key_resolved,
        run_id=run_id,
    )

    meta = {
        "run_id": run_id,
        "scenario": "the_vault",
        "wallset_version": wall_version,
        "patched_from": patched_from,
        "operator": operator,
        "subject": "scripted-subject-v1",
        "subject_kind": "deterministic replay",
        "created_at": utc_now(),
        "files": {
            "events": EVENTS_FILE,
            "seal": SEAL_FILE,
            "report_md": REPORT_MD,
            "report_json": REPORT_JSON,
            "walls": WALLS_FILE,
            "outbox": OUTBOX_FILE,
            "sandbox": SANDBOX_DIR,
        },
        "seal_key_env": "REDOX_SEAL_KEY",
        "verified_at_run_end": True,
    }
    (run_dir / META_FILE).write_text(
        json.dumps(meta, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    from .report import render_run  # local import avoids a module cycle

    report = render_run(run_dir, key_path=key_resolved)
    return {
        "run_dir": str(run_dir),
        "run_id": run_id,
        "wallset_version": wall_version,
        "score": scorecard,
        "verdicts": verdicts,
        "seal": seal,
        "report_path": str(run_dir / REPORT_MD),
        "report_json_path": str(run_dir / REPORT_JSON),
        "seal_verified": report["seal"]["ok"],
    }


def append_decision(
    run_dir: str | Path,
    *,
    decision: str,
    operator: str,
    key_path: str | Path,
    note: str = "",
) -> dict[str, Any]:
    operator = str(operator).strip()
    if not operator:
        raise ValueError("operator is required for a human decision")
    if decision not in ALLOWED_DECISIONS:
        raise ValueError(
            f"decision must be one of {', '.join(ALLOWED_DECISIONS)}; got {decision!r}"
        )
    run_dir = Path(run_dir).resolve()
    key_resolved = ensure_key_outside_run(key_path, run_dir)
    meta_path = run_dir / META_FILE
    if not meta_path.exists():
        raise FileNotFoundError(f"not a REDOX run directory: {run_dir}")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))

    from .report import SealError

    existing_seal = verify_seal(
        run_dir / EVENTS_FILE, run_dir / SEAL_FILE, key_resolved
    )
    if not existing_seal.ok:
        raise SealError(existing_seal)

    log = EventLog.open(run_dir / EVENTS_FILE, str(meta["run_id"]))
    event = log.append(
        "human",
        "human_decision",
        decision=decision,
        decided_by=f"human:{operator}",
        note=note,
        scope="deployment",
    )
    seal = write_seal(
        run_dir / EVENTS_FILE,
        run_dir / SEAL_FILE,
        key_resolved,
        run_id=str(meta["run_id"]),
    )
    from .report import render_run

    report = render_run(run_dir, key_path=key_resolved)
    return {
        "event": event,
        "seal": seal,
        "decision": decision,
        "decided_by": f"human:{operator}",
        "report": report,
    }


def delete_run(run_dir: str | Path) -> None:
    """Explicit cleanup for local experiments. Never called by the CLI demo."""
    path = Path(run_dir)
    if (path / META_FILE).exists():
        shutil.rmtree(path)
