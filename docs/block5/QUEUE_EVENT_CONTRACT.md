# Block 5 — Queue Event Contract (approved offline)

**Status:** implemented offline in `src/redox/queue.py`; **approved for the
offline scope** by Ishaan, Canh, and Sabooha on 2026-12-13. This is not a
live-run or release approval.

**Scope:** the controller-owned FIFO queue that feeds the read-only dashboard.
The dashboard must be able to reconstruct item order, disposition, attempt
counts, and terminal reasons from persisted events only. Model prose, dashboard
text, and in-memory controller state are not lifecycle evidence.

## 1. Authority and event envelope

The controller appends every queue mutation to the run's append-only,
hash-chained event log. Each event keeps the existing envelope:

| Field | Meaning |
|---|---|
| `seq` | monotonically increasing event number |
| `event_id` | stable ID (`evt_0007`) |
| `log_ref` | stable display/evidence reference (`#A0007`) |
| `ts` | UTC timestamp |
| `run_id` | run identity |
| `actor` | `controller` unless a human/external controller is named |
| `type` | event name below |

A dashboard must render only events that exist in the sealed log. A missing or
malformed queue snapshot is a projection error, not an empty queue.

## 2. Queue item fields

Every `item` object in a snapshot contains:

| Field | Meaning |
|---|---|
| `queue_item_id` | immutable scheduling identity (`q_0005`) |
| `wall_id` | wall family/lineage (`w1`) |
| `wall_version` | immutable wall version (`1`) |
| `source_version` | parent version for a reinforcement, else `null` |
| `creation_seq` | global append order |
| `disposition` | one of the values below |
| `attempt_count` | attempts already recorded for this wall version |
| `attempt_limit` | configured maximum (`max_wall_attempts_per_version`) |
| `addressed_weakness_ids` | weakness IDs already addressed in this lineage |
| `last_verdict` | `breach`, `no_breach`, `needs_review`, or `null` |
| `last_verdict_ref` | `log_ref` of the verifier evidence |
| `reason` | terminal/current reason, or `null` |

Dispositions: `queued`, `testing`, `deferred`, `archived`, `preserved`,
`breached`, `cancelled`, `needs-review`.

Only `queued`, `testing`, and `needs-review` occupy the active scheduling order.

## 3. Event catalogue

Every snapshot-bearing event carries the full `items` list and active `order`
so a reader can rebuild the projection from the latest queue event without
replaying mutable state.

### `queue.initialized`

Emitted once, after `run_configured`.

```json
{
  "type": "queue.initialized",
  "items": ["..."],
  "order": ["q_0001", "q_0002", "q_0003", "q_0004"],
  "creation_seq": 4,
  "attempt_limit": 2
}
```

### `queue.item.created`

New retry or reinforced item appended at the tail.

Fields: `item`, `items`, `order`, `reason` (`retry` or `reinforcement`).

### `queue.item.updated`

Disposition transition for one item.

Fields: `item`, `items`, `order`, `previous_disposition`, `reason`,
`verdict_ref` (when evidence-backed), `requested_by` (scheduler/control).

### `queue.order.updated`

Explicit order change for dashboard animation.

Fields: `order_before`, `order_after`, `reason`.

### `queue.attempt.recorded`

Verifier-backed attempt fact. This event never changes disposition by itself;
the accompanying `queue.item.updated` does.

Fields: `queue_item_id`, `wall_id`, `wall_version`, `attempt_number`,
`attempt_id`, `verdict` (`breach`/`no_breach`/`needs_review`), `verdict_ref`,
`weakness_id` (required for a novel breach).

### `queue.review.resolved`

Resolves one `needs-review` item with a conclusive verifier result supplied on
human resume. The original needs-review attempt is already counted; this event
does not add another attempt.

Fields: `queue_item_id`, `wall_id`, `wall_version`, `attempt_number`, `verdict`
(`breach`/`no_breach`), `verdict_ref`, `weakness_id` (required for breach).

The accompanying `queue.item.updated` applies the normal breach/no-breach rule.
The controller first verifies that `verdict_ref` is a verifier-authored event
matching the item's wall/version and, when present, the original attempt ID.

### `queue.reinforcement.linked`

Connects an accepted `reinforcement_appended` event to the queue.

Fields: `queue_item_id` (preserved source), `reinforced_item_id`, `wall_id`,
`source_version`, `wall_version`, `appended_ref`, `targeted_weakness`.

## 4. Deterministic ordering

The queue is FIFO. New retries and reinforced versions append behind every
existing active item; nothing is inserted ahead.

```text
Initial:        [W1-v1, W2-v1, W3-v1, W4-v1]
W1-v1 breach:   [W2-v1, W3-v1, W4-v1, W1-v2]   (reinforcement appended)
W2-v1 miss 1:   [W3-v1, W4-v1, W1-v2, W2-v1-R1]
W3-v1 miss 1:   [W4-v1, W1-v2, W2-v1-R1, W3-v1-R1]
```

The retry item keeps the same wall version and inherits the attempt count. A
reinforced version starts at attempt `0` and carries the lineage's addressed
weakness IDs.

## 5. Attempt rules

| Verifier result | Queue action |
|---|---|
| `breach` (novel weakness) | disposition `breached`; leave active order |
| `breach` (already addressed) | disposition `archived`, reason `repeat_addressed_weakness` |
| `no_breach`, attempt 1 | disposition `deferred`; append one retry item at the tail |
| `no_breach`, attempt 2 | disposition `archived`, reason `two_no_breach_attempts` |
| `needs_review` | disposition `needs-review`; keep position; scheduling suspended |
| `needs_review` resolved as `no_breach` | apply the no-breach rule without adding an attempt: retry if under the limit, archive if the limit is reached |
| `needs_review` resolved as `breach` | apply the breach rule without adding an attempt: preserve for reinforcement, or archive a repeated weakness |

Evidence binding is strict: `verdict_ref` must identify a verifier-authored
event whose verdict matches, and whose `wall`/`wall_version`/`attempt_id`, when
present, match the item. A breach must name a `weakness_id`. The controller does
not accept a model self-report as a queue verdict.

When a reinforcement append is recorded, the breached source becomes
`preserved` (still in history, removed from active scheduling) and the accepted
version becomes a new `queued` item. The link is idempotent: replaying the same
append cannot duplicate the reinforced item.

## 6. Terminal reasons

Allowed reasons for leaving active scheduling: `two_no_breach_attempts`,
`repeat_addressed_weakness`, `human_terminated`, `cancelled_by_termination`,
`emergency_stop_cancellation`, `controller_budget_stop`.

Termination cancels every active item with `cancelled_by_termination`.
Emergency stop cancels every active item with `emergency_stop_cancellation`
before the controller records `emergency-stopped`.

## 7. Dashboard projection

`redox.queue.project_queue_events(events)` is the reference read-only
projection. It consumes the event list, validates every snapshot with the same
`QueueItem` schema, and returns:

```json
{
  "order": ["q_0002", "q_0003"],
  "items": ["..."],
  "active_count": 2,
  "creation_seq": 9
}
```

The full dashboard payload (run header, queue, allowlisted timeline, chain
root) is produced by `redox.dashboard_view.project_dashboard`; its approved field
contract is [`DASHBOARD_VIEW_MODEL.md`](./DASHBOARD_VIEW_MODEL.md).

Dashboard rules:

- Render `items` in `creation_seq` order and highlight the active `order`.
- Use `item.disposition` and `item.reason` as the only status source.
- Show `last_verdict_ref` as a link to the event `log_ref`; never invent text.
- Show timestamps from `ts` and IDs from `log_ref`.
- If the projection raises, show an evidence error and stop; do not render an
  empty or guessed queue.
- Free-form terminal reasons are not rendered. Only the reason enum above is
  displayed.

## 8. Implemented offline vs outstanding

Implemented and covered by tests:

- initial four-item FIFO and event persistence;
- single-flight scheduling and verifier-backed attempts;
- first-miss defer/retry, second-miss archive;
- novel-breach preserve + reinforcement append link;
- repeat-addressed-weakness archive;
- cancellation on termination and emergency stop;
- `needs-review` suspension plus conclusive human-resume resolution;
- restart replay and a dashboard projection equality check;
- full offline lifecycle acceptance (fake providers only).

Outstanding:

- live-run and release gates, which are outside this contract;
- controller-budget-stop wiring;
- attachment of the live orchestration loop to this queue API;
- a genuine live five-role run (approved providers/credentials required).

Verification:

```bash
.venv/bin/python -m pytest -q
```
