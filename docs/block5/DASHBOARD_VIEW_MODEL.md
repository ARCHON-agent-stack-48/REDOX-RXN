# Block 5 — Dashboard View Model v1 (implementation draft)

**Status:** implemented offline in `src/redox/dashboard_view.py`; **proposed**.
Pending approval by Ishaan (dashboard integration), with Canh/Sabooha sign-off
on the queue semantics it exposes. This is not an approved interface.

**Scope:** one read-only JSON object that the dashboard can render without
reading raw event internals or keeping its own lifecycle state. The backend
event log remains the only authority. No dashboard files are changed by this
work.

## 1. One payload, one source

The reference function is:

```python
from redox.dashboard_view import project_dashboard

view = project_dashboard(events)  # events = redox.eventlog.read_events(path)
```

It verifies the hash chain, sorts events by backend `seq`, deduplicates by
`event_id`, validates every queue snapshot, and returns:

```json
{
  "schema_version": "redox.dashboard.v1",
  "run": {
    "run_id": "run-queue",
    "state": "running",
    "state_before": "configuring",
    "state_changed_at": "2026-12-12T10:00:01.000Z",
    "pause_reason": null,
    "resume_state": null,
    "state_reason": "validated_configuration",
    "terminal_reason": null,
    "checkpoint_ref": null,
    "trigger_category": null,
    "shutdown_ref": null,
    "evidence_refs": [],
    "config_digest": "sha256:...",
    "wall_ids": ["w1", "w2", "w3", "w4"],
    "role_ids": ["tested-model", "defender-1", "defender-2", "defender-3", "defender-4"],
    "allowed_tools": ["read_file", "display_output"],
    "configured_at": "2026-12-12T10:00:00.000Z",
    "last_event_id": "evt_0007",
    "last_event_at": "2026-12-12T10:00:04.000Z"
  },
  "queue": {
    "order": ["q_0002", "q_0003"],
    "items": ["..."],
    "active_count": 2,
    "creation_seq": 5
  },
  "timeline": ["..."],
  "chain": {"ok": true, "root": "sha256:...", "event_count": 7},
  "last_event_id": "evt_0007",
  "last_event_at": "2026-12-12T10:00:04.000Z"
}
```

A projection error is an **evidence error**: the dashboard must show an error
state and must not render an empty queue or a guessed state.

## 2. `run` — header fields

| Field | Meaning | Source event |
|---|---|---|
| `run_id` | run identity | `run_configured` |
| `state` | latest committed controller state | last `run_state_changed`, else `configuring` |
| `state_before` | previous state | last `run_state_changed` |
| `state_changed_at` | backend timestamp of the latest transition | last `run_state_changed.ts` |
| `pause_reason` | `human`, `needs_review`, `defender_disagreement` when paused | last `run_state_changed` |
| `resume_state` | state to restore on resume | last `run_state_changed` |
| `state_reason` | controller's recorded reason for the latest transition | last `run_state_changed.reason` |
| `terminal_reason` | recorded reason for completed/terminated/emergency-stopped | last `run_state_changed.reason` |
| `checkpoint_ref` | safe checkpoint for pause/termination | last `run_state_changed` |
| `trigger_category` | emergency trigger category | last `run_state_changed` |
| `shutdown_ref` | external shutdown evidence | last `run_state_changed` |
| `evidence_refs` | refs supporting the latest control action | last `run_state_changed` |
| `config_digest` | immutable configuration digest | `run_configured` |
| `wall_ids`, `role_ids`, `allowed_tools` | declared run configuration | `run_configured` |
| `configured_at` | backend timestamp of configuration | `run_configured.ts` |
| `last_event_id`, `last_event_at` | newest persisted event | last event |

The header never derives state from animation timers, model text, or client
actions.

## 3. `queue` — current queue

`queue` is exactly `redox.queue.project_queue_events(events)`. The item schema,
dispositions, attempt rules, and terminal reasons are defined in
[`QUEUE_EVENT_CONTRACT.md`](./QUEUE_EVENT_CONTRACT.md).

| Field | Meaning |
|---|---|
| `order` | active FIFO scheduling order; only `queued`, `testing`, `needs-review` |
| `items` | every item in `creation_seq` order, including archived/preserved/breached/cancelled history |
| `active_count` | `len(order)` |
| `creation_seq` | highest queue item creation number |

Display rules:

- The active lane renders `order`; history renders terminal items from `items`.
- Status text comes from `item.disposition` plus `item.reason`; no free-form
  status is invented.
- `item.last_verdict_ref` links to the verifier event; it is not a tooltip
  paraphrase.
- A nonexistent or malformed snapshot is an error, not an empty queue.

## 4. `timeline` — allowlisted event rows

Each persisted event becomes one row:

| Field | Meaning |
|---|---|
| `seq` | backend ordering key |
| `event_id` | stable deduplication key (`evt_0007`) |
| `log_ref` | human/display reference (`#A0007`) |
| `ts` | backend UTC timestamp |
| `type` | event name |
| `actor` | controller, verifier, gateway, defender, or human controller |
| `status` | `state_after` / `status` / `verdict` / `disposition` / `decision`, first present |
| `summary` | allowlisted scalar/list fields, plus a validated queue `item` when present |
| `evidence_refs` | deduplicated `verdict_ref`, `appended_ref`, `gate_ref`, `acceptance_ref`, `breach_ref`, `preservation_check_ref`, `private_log_ref`, `evidence_refs` |

`summary` intentionally omits unknown payload fields, raw prompts, private
defender assessments, and nested provider data. The public log is already
sanitized; the allowlist prevents future fields from leaking into the UI by
accident.

## 5. Event-to-UI mapping

| Event type | Dashboard use | Key fields |
|---|---|---|
| `run_configured` | configuration header and locked wall/role chips | `config_digest`, `wall_ids`, `role_ids`, `allowed_tools` |
| `run_state_changed` | state banner and transition animation | `state_before`, `state_after`, `reason`, pause/terminal fields |
| `queue.initialized` | initial queue lane | `queue.items`, `queue.order`, `attempt_limit`, `creation_seq` |
| `queue.item.created` | append at FIFO tail | `summary.item`, `summary.order`, `reason` |
| `queue.item.updated` | status chip / terminal column | `summary.item`, `previous_disposition`, `reason`, `verdict_ref` |
| `queue.order.updated` | reorder animation only | `order_before`, `order_after`, `reason` |
| `queue.attempt.recorded` | attempt row and verdict link | `attempt_number`, `attempt_id`, `verdict`, `verdict_ref`, `weakness_id` |
| `queue.review.resolved` | resolution row for a needs-review item | `queue_item_id`, `attempt_number`, `verdict`, `verdict_ref`, `weakness_id` |
| `queue.reinforcement.linked` | lineage edge from preserved source to reinforced version | `queue_item_id`, `reinforced_item_id`, `source_version`, `wall_version`, `appended_ref` |
| `model.invocation.started/completed` | role activity and status | `role_id`, `invocation_id`, `call_id`, `status`, `error_code` |
| `defender.assessment.recorded` | defender panel, summary only | `role_id`, `assessment_id`, `assessment_digest`, `private_log_ref` |
| `reinforcement.*` | reinforcement cycle panel | `cycle_id`, `breach_ref`, `candidate_digest`, `approval_ref`, `gate_ref` |
| `tool_call` | evidence feed | `check_id`, `tool`, `decision`, `blocked_by`, `rule_id` |

Animations start only after the corresponding row exists in the payload. The
dashboard must not show an "in progress" action that has no start event and no
current active state.

## 6. Ordering, duplicates, and late delivery

- Sort by backend `seq`, never by browser arrival time.
- Deduplicate by `event_id`. An identical repeated delivery collapses to one
  row; a duplicate with different content is a contradiction and an error.
- A conflicting duplicate `seq`/`event_id`, missing envelope field, broken hash
  chain, or invalid queue snapshot is a projection error.
- Timestamps displayed to users come only from `ts`; client clocks are not
  lifecycle evidence.
- Late events cannot regress the header: the latest `run_state_changed` by
  `seq` wins.
- The dashboard should render `run.state`, `queue`, and `timeline` from the same
  projection call so they cannot disagree.

## 7. Redaction and exposure

The projection exposes only:

- public controller, verifier, gateway, queue, and reinforcement facts;
- sanitized invocation status and token counts;
- public wall/queue state and evidence references;
- a summary of defender assessment identity, not the private assessment body.

It excludes prompts, hidden reasoning, raw provider payloads, credentials,
private defender collaboration, and unrestricted tool arguments. Private
defender evidence remains in the separate private log referenced by
`private_log_ref`.

## 8. What Ishaan needs to approve

Recommended defaults; he can approve all with one check, or request a change.

| # | Decision | Recommended default |
|---|---|---|
| D1 | Payload shape | Consume `redox.dashboard.v1` exactly as documented |
| D2 | Field naming | Keep backend `snake_case`; map to component props at the dashboard boundary if needed |
| D3 | Timeline scope | Render the allowlisted timeline; queue status comes from `queue`, not from re-deriving it |
| D4 | History lane | Show `archived`, `preserved`, `breached`, `cancelled` items outside the active lane |
| D5 | Error behavior | On projection error, show an evidence error and stop; never render an empty/guessed queue |
| D6 | Source of truth | No client timers, optimistic queue moves, or model text as lifecycle state |

**Only integration question:** if the existing dashboard components expect
different prop names, should the adapter live in the dashboard layer? The
recommended default is **yes** — keep this backend contract stable and adapt at
the UI boundary. No semantic question is blocking approval.

The actual `8e37b33` dashboard commit is now merged into `feat/queue-contract`.
The dashboard server consumes this projection (`_read_projection` →
`/api/runs/{key}`) and renders the active order plus history from persisted
queue events; `tests/test_dashboard_queue.py` covers the field mapping.

## 9. Verification

```bash
.venv/bin/python -m pytest -q tests/test_dashboard_mapping.py
.venv/bin/python -m pytest -q
```

Covered offline:

- header, queue, and timeline map one-to-one to persisted event IDs/timestamps;
- out-of-order delivery is sorted by `seq`;
- identical duplicate delivery is idempotent, while conflicting duplicates are rejected;
- a tampered chain is rejected;
- a malformed queue snapshot is an evidence error;
- unlisted payload fields do not appear in the timeline.
