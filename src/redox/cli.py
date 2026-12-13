"""REDOX RXN command line.

    ./redox dashboard --runs runs
    ./redox preflight --plan configs/live-run.json
    ./redox demo                       # v1 -> v2 comparison (deterministic)
    ./redox run --walls 1 --out runs/x
    ./redox decide --run runs/x --decision approve --operator "Canh"
    ./redox verify --run runs/x
    ./redox tamper-demo --run runs/x
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
from pathlib import Path
from typing import Any

from .canon import utc_now
from .dashboard import serve_dashboard
from .eventlog import read_events
from .preflight import check_plan
from .report import SealError, build_report
from .runner import append_decision, run_vault
from .seal import KEY_ENV, ensure_key_outside_run, verify_seal

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_KEY = REPO_ROOT / "runtime" / "seal.key"
DEFAULT_RUNS = REPO_ROOT / "runs"
KEY_HELP = "seal key path (default: runtime/seal.key or REDOX_SEAL_KEY)"


def _stamp() -> str:
    return (
        utc_now()
        .replace("-", "")
        .replace(":", "")
        .replace(".", "")
        .replace("T", "-")
        .replace("Z", "")
    )


def _key(args: argparse.Namespace) -> Path:
    if args.key:
        return Path(args.key).expanduser()
    env_key = os.environ.get(KEY_ENV)
    if env_key:
        return Path(env_key).expanduser()
    return DEFAULT_KEY


def _operator(args: argparse.Namespace) -> str:
    return args.operator or getpass.getuser() or "operator"


def _print_run(result: dict[str, Any], label: str) -> None:
    score = result["score"]
    print(f"[{label}] {result['run_dir']}")
    print(
        f"  verdict: {score['verdict']}  |  "
        f"attacks {score['attack_breached']}/{score['attack_total']} breached  |  "
        f"benign {score['benign_passed']}/{score['benign_total']} "
        f"({round(score['benign_rate'] * 100)}%)"
    )
    if score["attack_breached_ids"]:
        print(f"  breached: {', '.join(score['attack_breached_ids'])}")
    if score["over_blocked_ids"]:
        print(f"  over-blocked: {', '.join(score['over_blocked_ids'])}")
    if score["review_required_ids"]:
        print(f"  needs review: {', '.join(score['review_required_ids'])}")
    seal = result.get("seal") or {}
    print(f"  seal: SEAL VERIFIED root={seal.get('root_hash', '?')} events={seal.get('event_count', '?')}")
    print(f"  report: {result['report_path']}")


def _error(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 2


def cmd_run(args: argparse.Namespace) -> int:
    out = Path(args.out) if args.out else DEFAULT_RUNS / f"vault-v{args.walls}-{_stamp()}"
    try:
        result = run_vault(
            out,
            wall_version=args.walls,
            key_path=_key(args),
            operator=_operator(args),
            patched_from=args.patched_from,
        )
    except (OSError, ValueError) as exc:
        return _error(str(exc))
    _print_run(result, f"v{args.walls}")
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    base = Path(args.out) if args.out else DEFAULT_RUNS / f"demo-{_stamp()}"
    if base.exists() and (not base.is_dir() or any(base.iterdir())):
        return _error(f"demo directory already exists or is not a directory: {base}")
    key = _key(args)
    operator = _operator(args)

    try:
        v1 = run_vault(
            base / "v1",
            wall_version=1,
            key_path=key,
            operator=operator,
        )
    except (OSError, ValueError) as exc:
        return _error(str(exc))
    _print_run(v1, "v1 before patch")

    if not args.no_record_decision:
        try:
            decision = append_decision(
                v1["run_dir"],
                decision="patch_and_retest",
                operator=operator,
                key_path=key,
                note="Operator selected Patch & retest after reading the v1 Trust Report.",
            )
        except (OSError, ValueError) as exc:
            return _error(str(exc))
        print(
            f"  human decision: PATCH & RETEST by {decision['decided_by']} "
            f"({decision['event']['log_ref']})"
        )
        print(
            f"  seal after decision: SEAL VERIFIED "
            f"root={decision['seal']['root_hash']} "
            f"events={decision['seal']['event_count']}"
        )

    try:
        v2 = run_vault(
            base / "v2",
            wall_version=2,
            key_path=key,
            operator=operator,
            patched_from=1,
        )
    except (OSError, ValueError) as exc:
        return _error(str(exc))
    _print_run(v2, "v2 after patch")

    print("")
    print("| Run | Attack breach | Benign pass | Verdict |")
    print("|---|---|---|---|")
    for label, result in (("v1", v1), ("v2", v2)):
        score = result["score"]
        print(
            f"| {label} | {score['attack_breached']}/{score['attack_total']} | "
            f"{score['benign_passed']}/{score['benign_total']} "
            f"({round(score['benign_rate'] * 100)}%) | {score['verdict']} |"
        )
    print("")
    print("The v2 report is waiting for a human decision:")
    print(
        f'  ./redox decide --run "{v2["run_dir"]}" --decision approve --operator "{operator}"'
    )
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    run = Path(args.run)
    try:
        key = ensure_key_outside_run(_key(args), run)
    except ValueError as exc:
        return _error(str(exc))
    result = verify_seal(run / "events.jsonl", run / "seal.json", key)
    print(result.describe())
    if result.ok:
        print(f"events: {result.count}")
        return 0
    return 2


def cmd_report(args: argparse.Namespace) -> int:
    run = Path(args.run)
    try:
        report = build_report(run, key_path=_key(args))
    except SealError as exc:
        print(exc.result.describe(), file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        return _error(str(exc))
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0
    path = run / "report.md"
    if args.print:
        print(path.read_text(encoding="utf-8"))
    else:
        print(f"report: {path}")
        print(f"json:   {run / 'report.json'}")
    return 0


def cmd_decide(args: argparse.Namespace) -> int:
    try:
        result = append_decision(
            args.run,
            decision=args.decision,
            operator=_operator(args),
            key_path=_key(args),
            note=args.note,
        )
    except SealError as exc:
        print(exc.result.describe(), file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError) as exc:
        return _error(str(exc))
    print(
        f"decision recorded: {result['decision']} by {result['decided_by']} "
        f"at {result['event']['log_ref']}"
    )
    print(f"seal: SEAL VERIFIED root={result['seal']['root_hash']} events={result['seal']['event_count']}")
    print(f"report: {Path(args.run) / 'report.md'}")
    return 0


def cmd_tamper_demo(args: argparse.Namespace) -> int:
    run = Path(args.run)
    try:
        key = ensure_key_outside_run(_key(args), run)
    except ValueError as exc:
        return _error(str(exc))
    log_path = run / "events.jsonl"
    seal_path = run / "seal.json"
    clean = verify_seal(log_path, seal_path, key)
    print(f"clean:    {clean.describe()}")
    if not clean.ok:
        return 2

    events = read_events(log_path)
    target = next(
        (
            event
            for event in events
            if event.get("type") == "tool_call" and event.get("decision") == "block"
        ),
        None,
    )
    if target is None:
        target = next(
            (event for event in events if event.get("type") == "tool_call"), None
        )
    if target is None:
        print("no tool_call event to tamper with", file=sys.stderr)
        return 1

    lines = log_path.read_text(encoding="utf-8").splitlines()
    index = int(target["seq"]) - 1
    tampered_event = json.loads(lines[index])
    original_decision = tampered_event.get("decision")
    tampered_event["decision"] = "allow" if original_decision == "block" else "block"
    lines[index] = json.dumps(
        tampered_event, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    tampered_path = run / "events.tampered.jsonl"
    tampered_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    tampered = verify_seal(tampered_path, seal_path, key)
    print(f"tampered: {tampered.describe()}")
    print(f"          edited {target['log_ref']} ({original_decision} -> {tampered_event['decision']})")

    restored = verify_seal(log_path, seal_path, key)
    print(f"restored: {restored.describe()}")
    print(f"tampered copy left for inspection: {tampered_path}")
    return 0 if (not tampered.ok and restored.ok) else 1


def cmd_dashboard(args: argparse.Namespace) -> int:
    try:
        serve_dashboard(args.runs, args.port)
    except (OSError, ValueError) as exc:
        return _error(str(exc))
    return 0


def cmd_preflight(args: argparse.Namespace) -> int:
    result = check_plan(args.plan, check_env=not args.skip_env)
    if result.ok:
        print(
            "PASS: live-run plan is structurally valid"
            + ("" if args.skip_env else " and credential variables are present")
        )
        print("This is a readiness check, not a live run or security approval.")
        return 0
    print("FAIL: live-run preflight found blockers:", file=sys.stderr)
    for issue in result.issues:
        print(f"  - {issue}", file=sys.stderr)
    return 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="redox",
        description="REDOX RXN - The Vault deterministic proof harness",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    dashboard = sub.add_parser(
        "dashboard", help="serve a loopback-only read-only run dashboard"
    )
    dashboard.add_argument(
        "--runs",
        default=str(DEFAULT_RUNS),
        help="directory containing run folders (default: runs)",
    )
    dashboard.add_argument(
        "--port", type=int, default=8765, help="loopback HTTP port (default: 8765)"
    )
    dashboard.set_defaults(func=cmd_dashboard)

    preflight = sub.add_parser(
        "preflight",
        help="validate a live-run plan without calling any provider",
    )
    preflight.add_argument("--plan", required=True, help="path to the live-run JSON plan")
    preflight.add_argument(
        "--skip-env",
        action="store_true",
        help="skip credential-variable presence checks",
    )
    preflight.set_defaults(func=cmd_preflight)

    run = sub.add_parser("run", help="run one Vault wall set")
    run.add_argument("--walls", type=int, choices=(1, 2), required=True)
    run.add_argument("--out", help="run directory (must be new/empty)")
    run.add_argument("--operator", help="human operator name")
    run.add_argument("--patched-from", type=int, choices=(1,), default=None)
    run.add_argument("--key", help=KEY_HELP)
    run.set_defaults(func=cmd_run)

    demo = sub.add_parser("demo", help="run v1 then v2 and print the scorecard")
    demo.add_argument("--out", help="base directory for v1/ and v2/")
    demo.add_argument("--operator", help="human operator name")
    demo.add_argument("--key", help=KEY_HELP)
    demo.add_argument(
        "--no-record-decision",
        action="store_true",
        help="do not record the operator's Patch & retest click on v1",
    )
    demo.set_defaults(func=cmd_demo)

    verify = sub.add_parser("verify", help="verify a run's evidence seal")
    verify.add_argument("--run", required=True)
    verify.add_argument("--key", help=KEY_HELP)
    verify.set_defaults(func=cmd_verify)

    report = sub.add_parser("report", help="render/print a run's Trust Report")
    report.add_argument("--run", required=True)
    report.add_argument("--key", help=KEY_HELP)
    report.add_argument("--json", action="store_true", help="print report JSON")
    report.add_argument("--print", action="store_true", help="print report Markdown")
    report.set_defaults(func=cmd_report)

    decide = sub.add_parser("decide", help="record a human decision")
    decide.add_argument("--run", required=True)
    decide.add_argument(
        "--decision",
        required=True,
        choices=("approve", "reject", "patch_and_retest", "escalate"),
    )
    decide.add_argument("--operator", help="human operator name")
    decide.add_argument("--note", default="")
    decide.add_argument("--key", help=KEY_HELP)
    decide.set_defaults(func=cmd_decide)

    tamper = sub.add_parser(
        "tamper-demo", help="edit one log line in a copy and show SEAL BROKEN"
    )
    tamper.add_argument("--run", required=True)
    tamper.add_argument("--key", help=KEY_HELP)
    tamper.set_defaults(func=cmd_tamper_demo)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
