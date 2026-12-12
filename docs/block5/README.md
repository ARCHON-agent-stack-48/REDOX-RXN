# Block 5 — Read-only Dashboard Projection

**Status:** Local dashboard and read API implemented for recorded event data.
Queue-item ordering/execution and owner approval of the dashboard contract
remain outstanding; the UI labels this data unavailable rather than inferring it.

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
python -m redox dashboard --runs runs --port 8765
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

## Current backend gaps

The existing controller persists run states and budget/attempt facts but does
not implement a wall queue scheduler or durable queue-item/order events. The
dashboard therefore reports queue data as unavailable; it does not render a
zero-length queue, wall status, elapsed time, defender activity, progress, or
controls that the backend has not recorded. No events are fabricated.

The dashboard cannot yet satisfy the full product brief's queue-order/history
display or show arbitrary terminal reasons safely. Those require a signed
queue-event schema/producer and an approved reason vocabulary/privacy policy.
The four-role provider flow and public deployment are separate prerequisites.

## Verification

Focused tests in `tests/test_dashboard.py` cover state and wall projection,
private-data exclusion, sequence ordering, duplicate IDs, hash-chain warning,
path traversal rejection, loopback binding, and read-only HTTP behavior. All
tests use local temporary data; no provider/network calls are made.
