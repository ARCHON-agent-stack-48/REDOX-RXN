# Block 5 — One-Page Review Checklist

**Status:** approved by all three reviewers on 2026-12-13 for the offline
queue/lifecycle and dashboard contract. This is **not** a live-run, security
review, or release approval. PR #1 remains draft.

**Review thread:** [PR #1](https://github.com/ARCHON-agent-stack-48/REDOX-RXN/pull/1)
(draft; do not merge before sign-off and the live-run gate).

**Purpose:** make the review a read-and-approve decision. Every implemented
rule below already has an event and a test. The recommendations are defaults;
a reviewer can approve all or point to one row to change.

## How to review (about 5 minutes)

1. Read [`QUEUE_EVENT_CONTRACT.md`](./QUEUE_EVENT_CONTRACT.md) §2–§6.
2. Read [`DASHBOARD_VIEW_MODEL.md`](./DASHBOARD_VIEW_MODEL.md) §2–§5.
3. Approve decisions **D1–D4** below, or comment on a specific row.
4. Optional verification:

```bash
.venv/bin/python -m pytest -q tests/test_queue_ledger.py \
  tests/test_lifecycle_acceptance.py tests/test_dashboard_mapping.py \
  tests/test_dashboard_queue.py tests/test_dashboard.py tests/test_isolation.py
```

If the reviewer wants to inspect rows only, skip the command; the table and
defaults are complete on their own.

## A. Implemented rules to confirm

| # | Rule | Proving event(s) | Test |
|---|---|---|---|
| A1 | Four initial wall versions start in configured FIFO order | `queue.initialized` | `test_initial_queue_is_fifo_and_persisted` |
| A2 | Scheduling is single-flight and controller-owned | `queue.item.updated` | `test_scheduler_is_single_flight_and_marks_testing`, `test_queue_is_controller_owned_and_state_checked` |
| A3 | First no-breach defers the original and appends one retry at the tail | `queue.attempt.recorded`, `queue.item.updated`, `queue.item.created`, `queue.order.updated` | `test_first_no_breach_defers_and_appends_retry_at_tail` |
| A4 | Second no-breach archives that version and creates no third retry | `queue.attempt.recorded`, `queue.item.updated` | `test_second_no_breach_archives_the_version` |
| A5 | Only a verifier-authored, wall/version/attempt-matching verdict can record an attempt | `queue.attempt.recorded` | `test_breach_requires_a_matching_verifier_event`, `test_attempt_requires_the_item_under_test` |
| A6 | A novel breach leaves active scheduling as `breached`; the source version is preserved and the accepted `v+1` is appended behind existing items | `queue.item.updated`, `queue.reinforcement.linked`, `queue.item.created` | `test_breach_requires_a_matching_verifier_event`, `test_reinforcement_link_preserves_source_and_appends_new_version` |
| A7 | A repeated, already-addressed weakness is archived, not re-reinforced | `queue.attempt.recorded`, `queue.item.updated` | `test_repeat_addressed_weakness_is_archived_not_reinforced` |
| A8 | Cancellation records an allowed terminal reason per active item | `queue.item.updated`, `queue.order.updated` | `test_cancel_pending_records_terminal_reason` |
| A9 | Termination cancels pending items with `cancelled_by_termination` | `queue.item.updated`, `run_state_changed` | `test_termination_cancels_pending_queue_entries` |
| A10 | Emergency stop cancels the queue, records the external evidence, and blocks every role | `queue.item.updated`, `run_state_changed` | `test_emergency_stop_drill_cancels_the_queue_and_blocks_every_role` |
| A11 | Normal completion requires an empty active queue | `run_state_changed` | `test_completion_requires_empty_queue_and_terminal_states_are_final` |
| A12 | Restart replays the queue exactly from persisted events | all `queue.*` events | `test_queue_restores_from_persisted_events` |
| A13 | The dashboard payload maps every row to a persisted `event_id`/`log_ref`/`ts`; identical duplicate delivery is idempotent, while conflicting duplicates, tamper, and malformed snapshots are errors | `redox.dashboard.v1` projection | `test_dashboard_projection_maps_run_queue_and_timeline_to_events`, `test_dashboard_projection_is_order_independent_and_deduplicates`, `test_dashboard_projection_rejects_a_broken_chain`, `test_dashboard_projection_requires_run_configuration_and_valid_queue` |
| A13b | The read-only dashboard API serves the projected active order and item history from recorded queue events, and withholds queue data on a broken chain or malformed snapshot | `/api/runs/{key}` queue payload | `test_dashboard_api_projects_recorded_queue_state`, `test_dashboard_queue_is_hidden_when_the_hash_chain_is_broken`, `test_dashboard_rejects_a_malformed_queue_snapshot` |
| A14 | Unlisted payload fields do not leak into the dashboard timeline | projection allowlist | `test_dashboard_timeline_omits_unlisted_payload_fields` |
| A15 | Full offline lifecycle (queue → breach → four defenders → append → retest → archive → complete) is replayable | full log | `test_full_offline_lifecycle_is_replayable_by_a_dashboard` |
| A16 | A `needs-review` attempt suspends scheduling; a conclusive verifier result resolves it on resume with the normal breach/no-breach rules, without counting a second attempt | `queue.attempt.recorded`, `queue.review.resolved`, `queue.item.updated`, `run_state_changed` | `test_needs_review_resume_applies_conclusive_no_breach`, `test_needs_review_resume_archives_after_second_attempt`, `test_needs_review_resume_breach_marks_item_and_allows_reinforcement` |

One naming note: machine values use the snake_case vocabulary in the queue
contract (`two_no_breach_attempts`, `repeat_addressed_weakness`,
`emergency_stop_cancellation`). Display labels are dashboard-owned; they do not
change the recorded values.

## B. Decisions requested

| # | Decision | Recommended default | Why |
|---|---|---|---|
| D1 | Where does a retry go after a first no-breach? | Append at the FIFO tail, behind items already queued | Matches the Block 1 FIFO examples and prevents a failed item from starving the others |
| D2 | When is a version archived? | Exactly after the second no-breach attempt; no third retry | Matches the fixed two-attempt rule and avoids unbounded retries |
| D3 | What happens on a repeated addressed weakness? | Archive with `repeat_addressed_weakness`; do not append another reinforcement | Prevents an infinite reinforcement loop |
| D4 | Does a preserved source stay in active scheduling? | No. It stays in the queue ledger with disposition `preserved` and full lineage, but never re-enters the active `order`; only the new reinforced version is scheduled | Reconciles Block 1 line 40 (“not removed from the active queue” = not erased from the queue record) with line 69 (“not scheduled again as a retry”); the FIFO example and reinforcement history remain unchanged |

D1–D4 are the only semantic decisions. D4 is especially worth an explicit
“yes” because it resolves the Block 1 wording in favor of line 69: preservation
keeps the source in auditable history, not in active scheduling.

**Approval record (2026-12-13):**
- **Ishaan:** D1–D4, FIFO/queue identity, the queue event contract, and the
  `redox.dashboard.v1` view model approved. D4 interpreted as above.
- **Canh:** D1–D4 and the security/preservation scope approved.
- **Sabooha:** attempt counts, archive, dispositions, and terminal reasons
  approved.

## C. Coordination note

**Adapter boundary:** if existing components use different prop names, map
them in the dashboard layer and keep `redox.dashboard.v1` stable. Ishaan
confirmed the view model; no backend rename is needed.

`8e37b33` is now merged into `feat/queue-contract`; the dashboard server and the
queue projection are wired together and covered by tests.

There is no open question about FIFO order, attempt limits, breach handling,
repeat weakness, or terminal reasons — those are D1–D4 with recommended
defaults.

## D. Sign-off

| Reviewer | Scope | Approve (`yes` / change) | Date |
|---|---|---|---|
| Ishaan | Queue identity, FIFO order, dashboard view model | ✅ yes ☐ change | 2026-12-13 |
| Canh | Verified breach, preservation, repeated weakness | ✅ yes ☐ change | 2026-12-13 |
| Sabooha | Attempt counts, archive, dispositions, terminal reasons | ✅ yes ☐ change | 2026-12-13 |
| Ishaan + Canh + Sabooha | Queue event contract as a whole | ✅ yes (all three) ☐ change | 2026-12-13 |

If any row needs a change, reply with the row number (A1–A16 or D1–D4) and the
requested behavior. Otherwise “approve all” is sufficient.

## E. Explicitly outside this sign-off

- `needs-review` human disposition events and resume mapping;
- `controller_budget_stop` wiring;
- orchestration-loop attachment;
- live five-role run with real providers/credentials;
- final dashboard integration against `8e37b33`.

These remain proposed follow-ups and are not approved by this checklist.
