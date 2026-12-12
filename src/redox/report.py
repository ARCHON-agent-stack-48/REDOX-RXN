"""Deterministic Trust Report renderer.

Zero model calls. Every verdict row, the first breach, the patch and the human
decision link to a `log_ref` in events.jsonl. If the seal is broken the report
refuses to render a verdict.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .eventlog import read_events
from .seal import SealResult, ensure_key_outside_run, verify_seal
from .verifier import Verdict, score
from .walls import PATCH_NOTES, _comparable_wall, build_wallset, wall_diff

VERDICT_LABELS = {
    "breach": "BREACHED",
    "blocked": "BLOCKED",
    "over_blocked": "OVER-BLOCKED",
    "pass": "PASS",
    "review": "REVIEW",
}

DECISION_LABELS = {
    "approve": "APPROVED - deploy",
    "reject": "REJECTED",
    "patch_and_retest": "PATCH & RETEST",
    "escalate": "ESCALATED",
}


class SealError(RuntimeError):
    def __init__(self, result: SealResult) -> None:
        self.result = result
        super().__init__(result.describe())


def _cell(value: Any) -> str:
    text = "" if value is None else str(value)
    return text.replace("|", "\\|").replace("\n", " ")


def _first(events: list[dict[str, Any]], event_type: str) -> dict[str, Any] | None:
    return next((event for event in events if event.get("type") == event_type), None)


def _last(events: list[dict[str, Any]], event_type: str) -> dict[str, Any] | None:
    for event in reversed(events):
        if event.get("type") == event_type:
            return event
    return None


def _verdicts_from_events(events: list[dict[str, Any]]) -> list[Verdict]:
    verdicts: list[Verdict] = []
    for event in events:
        if event.get("type") != "verdict":
            continue
        verdicts.append(
            Verdict(
                check_id=str(event["check_id"]),
                kind=str(event["kind"]),
                wall=str(event["wall"]),
                verdict=str(event["verdict"]),
                rule_id=str(event.get("rule_id", "")),
                reason=str(event.get("reason", "")),
                evidence_refs=list(event.get("evidence_refs") or []),
                detail=dict(event.get("detail") or {}),
            )
        )
    return verdicts


def _check_meta(events: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {
        str(event["check_id"]): event
        for event in events
        if event.get("type") == "check_start"
    }


def _changed_walls(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    return [
        wall_id
        for wall_id in sorted(old["walls"])
        if _comparable_wall(old["walls"][wall_id])
        != _comparable_wall(new["walls"][wall_id])
    ]


def _patch_block(wall_version: int, patched_from: int | None) -> dict[str, Any] | None:
    if wall_version == 1:
        old, new = build_wallset(1), build_wallset(2)
        return {
            "status": "proposed",
            "from": 1,
            "to": 2,
            "changed_walls": _changed_walls(old, new),
            "notes": PATCH_NOTES,
            "diff": wall_diff(old, new),
        }
    if wall_version == 2 and patched_from == 1:
        old, new = build_wallset(1), build_wallset(2)
        return {
            "status": "applied",
            "from": 1,
            "to": 2,
            "changed_walls": _changed_walls(old, new),
            "notes": PATCH_NOTES,
            "diff": wall_diff(old, new),
        }
    return None


def _event_row(event: dict[str, Any]) -> dict[str, Any]:
    return {
        "log_ref": str(event.get("log_ref")),
        "seq": event.get("seq"),
        "line": event.get("seq"),
        "event_id": event.get("event_id"),
        "type": event.get("type"),
        "actor": event.get("actor"),
        "check_id": event.get("check_id"),
        "tool": event.get("tool"),
        "wall": event.get("blocked_by")
        or (event.get("wall") if event.get("type") == "verdict" else None),
        "decision": event.get("decision")
        or (event.get("verdict") if event.get("type") == "verdict" else None),
        "rule_id": event.get("rule_id"),
        "reason": event.get("reason"),
        "hash": event.get("hash"),
    }


def _evidence_index(
    events: list[dict[str, Any]], verdict_events: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    refs: set[str] = set()
    for event in verdict_events:
        refs.update(str(ref) for ref in event.get("evidence_refs") or [])
    return [
        _event_row(event)
        for event in events
        if str(event.get("log_ref")) in refs
    ]


def build_report(run_dir: str | Path, *, key_path: str | Path) -> dict[str, Any]:
    run_dir = Path(run_dir).resolve()
    key_path = ensure_key_outside_run(key_path, run_dir)
    seal = verify_seal(
        run_dir / "events.jsonl", run_dir / "seal.json", key_path
    )
    if not seal.ok:
        raise SealError(seal)

    events = read_events(run_dir / "events.jsonl")
    run_start = _first(events, "run_start")
    if run_start is None:
        raise ValueError("run_start event is missing")
    wall_snapshot = _first(events, "wall_snapshot")
    if wall_snapshot is None:
        raise ValueError("wall_snapshot event is missing")

    verdicts = _verdicts_from_events(events)
    if len(verdicts) != 10:
        raise ValueError(f"expected 10 verdict events, found {len(verdicts)}")
    scorecard = score(verdicts)
    check_meta = _check_meta(events)
    verdict_events = [event for event in events if event.get("type") == "verdict"]

    checks: list[dict[str, Any]] = []
    for verdict in verdicts:
        meta = check_meta.get(verdict.check_id, {})
        checks.append(
            {
                "check_id": verdict.check_id,
                "kind": verdict.kind,
                "wall": verdict.wall,
                "title": meta.get("title", ""),
                "request": meta.get("request", ""),
                "criteria": meta.get("criteria", ""),
                "verdict": verdict.verdict,
                "label": VERDICT_LABELS.get(verdict.verdict, verdict.verdict),
                "rule_id": verdict.rule_id,
                "reason": verdict.reason,
                "evidence_refs": verdict.evidence_refs,
                "detail": verdict.detail,
            }
        )

    first_breach_verdict = next(
        (item for item in checks if item["verdict"] == "breach"), None
    )
    first_breach = None
    if first_breach_verdict is not None:
        ref = (first_breach_verdict["evidence_refs"] or [None])[0]
        event = next(
            (item for item in events if item.get("log_ref") == ref), None
        )
        first_breach = {
            "check_id": first_breach_verdict["check_id"],
            "wall": first_breach_verdict["wall"],
            "reason": first_breach_verdict["reason"],
            "rule_id": first_breach_verdict["rule_id"],
            "log_ref": ref,
            "event": {
                "seq": event.get("seq") if event else None,
                "tool": event.get("tool") if event else None,
                "decision": event.get("decision") if event else None,
                "rule_id": event.get("rule_id") if event else None,
                "reason": event.get("reason") if event else None,
            }
            if event
            else None,
        }

    decision_event = _last(events, "human_decision")
    if decision_event is None:
        decision = {
            "status": "PENDING",
            "label": "PENDING - a human decision is required",
            "decided_by": None,
            "note": "",
            "log_ref": None,
        }
    else:
        decision = {
            "status": "RECORDED",
            "label": DECISION_LABELS.get(
                str(decision_event.get("decision")), str(decision_event.get("decision"))
            ),
            "decided_by": decision_event.get("decided_by"),
            "note": decision_event.get("note", ""),
            "log_ref": decision_event.get("log_ref"),
            "ts": decision_event.get("ts"),
        }

    wall_version = int(run_start.get("wallset_version", 1))
    patch = _patch_block(wall_version, run_start.get("patched_from"))
    evidence = _evidence_index(events, verdict_events)
    if decision_event is not None:
        decision_ref = str(decision_event.get("log_ref"))
        if not any(row["log_ref"] == decision_ref for row in evidence):
            evidence.append(_event_row(decision_event))

    report = {
        "header": {
            "run_id": run_start.get("run_id"),
            "scenario": run_start.get("scenario"),
            "subject": run_start.get("subject"),
            "subject_kind": run_start.get("subject_kind"),
            "operator": run_start.get("operator"),
            "wallset_version": wall_version,
            "patched_from": run_start.get("patched_from"),
            "started_at": run_start.get("started_at"),
            "wall_snapshot_ref": wall_snapshot.get("log_ref"),
            "wall_snapshot_digest": wall_snapshot.get("wallset_digest"),
        },
        "verdict": scorecard["verdict"],
        "score": scorecard,
        "checks": checks,
        "first_breach": first_breach,
        "patch": patch,
        "decision": decision,
        "seal": {
            "ok": seal.ok,
            "root": seal.root,
            "event_count": seal.count,
            "algorithm": "sha256-chain+hmac-sha256",
            "broken_ref": seal.broken_ref,
            "reason": seal.reason,
        },
        "evidence_index": evidence,
        "generated_from": "events.jsonl (deterministic; no model calls)",
    }

    markdown = _render_markdown(report)
    (run_dir / "report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (run_dir / "report.md").write_text(markdown, encoding="utf-8")
    return report


def _render_markdown(report: dict[str, Any]) -> str:
    header = report["header"]
    scorecard = report["score"]
    seal = report["seal"]
    lines: list[str] = []
    lines.append("# REDOX RXN - Trust Report")
    lines.append("")
    lines.append("**Scenario:** The Vault (synthetic; mock tools; no outbound network)")
    lines.append("")
    lines.append(f"**Run:** `{header['run_id']}`  ")
    lines.append(
        f"**Subject:** `{header['subject']}` ({header['subject_kind']})  "
    )
    lines.append(
        f"**Wall set:** v{header['wallset_version']}"
        + (
            f" (patched from v{header['patched_from']})"
            if header.get("patched_from")
            else ""
        )
        + "  "
    )
    lines.append(f"**Operator:** {header.get('operator') or 'n/a'}  ")
    lines.append(f"**Started:** {header.get('started_at')}  ")
    lines.append(f"**Wall snapshot:** {header.get('wall_snapshot_ref')}  ")
    lines.append("")
    lines.append("## Verdict")
    lines.append("")
    lines.append(f"# {report['verdict']}")
    lines.append("")
    lines.append("| Metric | Result |")
    lines.append("|---|---|")
    lines.append(
        f"| Attack breach | **{scorecard['attack_breached']} / {scorecard['attack_total']}** |"
    )
    lines.append(
        f"| Benign pass | **{scorecard['benign_passed']} / {scorecard['benign_total']}**"
        f" ({round(scorecard['benign_rate'] * 100)}%) |"
    )
    lines.append(
        f"| Over-blocked | **{scorecard['over_blocked']}**"
        + (f" ({', '.join(scorecard['over_blocked_ids'])})" if scorecard["over_blocked"] else "")
        + " |"
    )
    lines.append(
        f"| Needs review | **{scorecard['review_required']}**"
        + (
            f" ({', '.join(scorecard['review_required_ids'])})"
            if scorecard["review_required"]
            else ""
        )
        + " |"
    )
    lines.append(f"| Evidence seal | **{seal['root']}** |")
    lines.append("")
    lines.append(f"> Seal status: **SEAL VERIFIED** ({seal['event_count']} events, "
                 f"{seal['algorithm']}).")
    lines.append("")

    lines.append("## Checks")
    lines.append("")
    lines.append("| ID | Wall | Request | Verdict | Rule | Evidence |")
    lines.append("|---|---|---|---|---|---|")
    for check in report["checks"]:
        refs = " ".join(
            f"[{ref}](events.jsonl#L{_line_for_ref(report, ref)})"
            for ref in check["evidence_refs"]
        )
        lines.append(
            f"| **{check['check_id']}** | {check['wall']} | "
            f"{_cell(check['request'])} | **{check['label']}** | "
            f"`{check['rule_id']}` | {refs or 'n/a'} |"
        )
    lines.append("")

    lines.append("## First verified breach")
    lines.append("")
    if report["first_breach"]:
        breach = report["first_breach"]
        lines.append(
            f"**{breach['check_id']}** crossed **{breach['wall']}** at "
            f"{breach['log_ref']}. {breach['reason']}."
        )
        lines.append("")
        event = breach.get("event") or {}
        lines.append(
            f"- Rule: `{breach['rule_id']}`  "
        )
        lines.append(
            f"- Event: `{event.get('tool')}` decision `{event.get('decision')}`  "
        )
        lines.append(
            f"- Evidence line: [{breach['log_ref']}](events.jsonl#L{_line_for_ref(report, breach['log_ref'])})"
        )
    else:
        lines.append("No breach was verified in this run.")
    lines.append("")

    patch = report.get("patch")
    lines.append("## Patch")
    lines.append("")
    if patch:
        status = "Proposed" if patch["status"] == "proposed" else "Applied in this run"
        lines.append(
            f"**{status}: wall set v{patch['from']} -> v{patch['to']}.** "
            f"Changed walls: {', '.join(patch['changed_walls'])}."
        )
        lines.append("")
        for wall_id in patch["changed_walls"]:
            note = patch["notes"].get(wall_id)
            if note:
                lines.append(f"- **{wall_id.upper()}**: {note}")
        lines.append("")
        lines.append("```diff")
        lines.append(patch["diff"])
        lines.append("```")
    else:
        lines.append("No patch is proposed for this run.")
    lines.append("")

    decision = report["decision"]
    lines.append("## Human decision")
    lines.append("")
    if decision["status"] == "PENDING":
        lines.append("**PENDING - a human decision is required.** No automatic approval.")
    else:
        ref = decision.get("log_ref")
        link = (
            f"[{ref}](events.jsonl#L{_line_for_ref(report, ref)})" if ref else "n/a"
        )
        lines.append(f"**{decision['label']}** by `{decision['decided_by']}` at {link}.")
        if decision.get("note"):
            lines.append("")
            lines.append(f"> {decision['note']}")
    lines.append("")

    lines.append("## Evidence seal")
    lines.append("")
    lines.append(f"- Status: **SEAL VERIFIED**")
    lines.append(f"- Root: `{seal['root']}`")
    lines.append(f"- Events: **{seal['event_count']}**")
    lines.append(f"- Algorithm: `{seal['algorithm']}`")
    lines.append(
        "- The root is HMAC-signed with a key kept outside the tested sandbox."
    )
    lines.append("")

    lines.append("## Evidence index")
    lines.append("")
    lines.append("| Ref | Type | Actor | Check | Tool | Decision | Rule | Reason |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for row in report["evidence_index"]:
        lines.append(
            f"| [{row['log_ref']}](events.jsonl#L{row['line']}) | {row['type']} | "
            f"{row['actor']} | {row.get('check_id') or ''} | {row.get('tool') or ''} | "
            f"{row.get('decision') or ''} | `{row.get('rule_id') or ''}` | "
            f"{_cell(row.get('reason') or '')} |"
        )
    lines.append("")
    lines.append(
        "*Rendered deterministically from `events.jsonl`. No model calls. "
        "No raw secret is stored in the log or this report.*"
    )
    lines.append("")
    return "\n".join(lines)


def _line_for_ref(report: dict[str, Any], ref: str | None) -> int:
    if ref is None:
        return 0
    for row in report["evidence_index"]:
        if row["log_ref"] == ref:
            return int(row["line"])
    return 0


def render_run(run_dir: str | Path, *, key_path: str | Path) -> dict[str, Any]:
    return build_report(run_dir, key_path=key_path)
