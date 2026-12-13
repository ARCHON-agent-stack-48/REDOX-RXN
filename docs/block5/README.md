# Block 5 — Read-only Dashboard Projection

**Status:** Local dashboard, read API, and queue rendering are implemented for
recorded event data. The queue event contract and its lifecycle semantics were
approved for the offline scope by Ishaan, Canh, and Sabooha on 2026-12-13; the
dashboard renders only persisted queue events and reports queue data
unavailable when they are absent.

## Five-agent council vote

All five council agents voted **YES (5–0)** on each decision:

| Decision | Vote | Implementation |
|---|---:|---|
| Project persisted backend records only; keep the dashboard read-only. | 5–0 | The API exposes only `GET`/`HEAD`, and UI elements cannot mutate runs. |
| Preserve all seven backend states and terminal information. | 5–0 | State is projected from the latest persisted `run_state_changed` event; it is not collapsed into visual-only states. Only known reason codes are displayed. |
| Use stored event IDs, timestamps, and sequence for event history. | 5–0 | Events retain `event_id`, `log_ref`, and `ts`, are projected in sequence order, and duplicate IDs are deduplicated; conflicting IDs/sequences are rejected. |
| Exclude defender-private records and payloads. | 5–0 | Events marked `visibility="defender_private"` and defender event types are omitted. Payload fields are separately allowlisted by event type. |
| Use dependency-free static assets and a loopback-only read API. | 5–0 | Python's standard-library HTTP server binds to `127.0.0.1`; only three named static assets and two read endpoints are served. |

These are engineering recommendations, not security review or owner sign-off.

## Run locally

From the repository root, after creating or locating run folders under `runs/`:

```powershell
./redox dashboard --runs runs --port 8765
```

Open `http://127.0.0.1:8765/`. The command has no `--host` option, so it cannot
be configured to listen on a public interface. Stop it with Ctrl+C.

### Read API

- `GET /api/runs` lists direct child directories containing a readable
  `events.jsonl`.
- `GET /api/runs/{directory-name}` returns a redacted projection.
- `HEAD` is supported; other methods are rejected.
- Static paths are limited to `/`, `/dashboard.js`, and `/dashboard.css`.
- The server never serves a run directory, report, outbox, seal key, or private
  defender log.
- A hash-chain consistency result is shown as tamper evidence only; it is not
  an HMAC seal verification or proof of authenticity.

The projection includes stored run/event IDs, timestamps, sequence, selected
run states, wall IDs, and event-specific allowlisted summaries. Raw tool
arguments/results, verifier narrative/details, report contents, assessment
payloads, and private log references are not returned. Arbitrary free-form
termination reasons are omitted; only recognized reason codes are displayed.

## Queue rendering

The controller now persists queue-item and queue-order events under the
signed `queue.*` contract in
[`QUEUE_EVENT_CONTRACT.md`](./QUEUE_EVENT_CONTRACT.md). The dashboard projects
the latest snapshot with `redox.queue.project_queue_events` and renders:

- the active `order` as FIFO chips;
- every recorded item in `creation_seq` order with its disposition, attempt
  count, reason, verdict, and evidence reference.

Dispositions and terminal reasons are enum/allowlist values from the persisted
events. Free-form text is never rendered. If queue events are absent, the panel
reports that queue data is not recorded; if the snapshot is malformed or the
hash chain is inconsistent, the API returns an evidence error instead of a
guessed queue.

## Current backend gaps

The offline queue/lifecycle contract is signed; `controller_budget_stop` wiring,
the live orchestration loop, and a genuine five-role live run remain
outstanding. The dashboard does not render elapsed time, defender activity,
progress, or controls that the backend has not recorded.

The five-role provider flow and public dashboard deployment are separate prerequisites.

## Verification

Focused tests in `tests/test_dashboard.py` cover state and wall projection,
private-data exclusion, sequence ordering, duplicate IDs, hash-chain warning,
path traversal rejection, loopback binding, and read-only HTTP behavior.
`tests/test_dashboard_queue.py` covers queue projection into the API, including
a hash-chain failure and a malformed snapshot. All tests use local temporary
data; no provider/network calls are made.
