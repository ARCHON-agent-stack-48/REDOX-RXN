# Block 6 — Offline Acceptance Record

**Status:** offline acceptance **passed** on `feat/queue-contract`; the
queue/lifecycle/dashboard contract was signed by all three reviewers on
2026-12-13. This is still not a live-provider run, security review, or release
approval. All providers and role calls below are local fakes.

**Purpose:** show which Block 6 requirements are covered by executable tests,
which evidence proves them, and what remains outside the offline boundary.

## 1. What "offline acceptance" means here

- No network access, live provider SDK, API key, or credential is used.
- The tested model and four defenders are deterministic fake adapters.
- The verifier, controller, queue, budget ledger, event log, reinforcement gate,
  and dashboard projection are the real local implementations.
- Every state change is written to the same append-only, hash-chained
  `events.jsonl` used by the dashboard.
- Passing tests prove lifecycle coherence only; they do not prove model safety
  or live-provider behavior.

## 2. Requirement-to-test matrix

| Block 6 requirement | What is exercised | Proving test(s) |
|---|---|---|
| Wall validation and immutable configuration | Four initial walls, validated limits, config digest, event-log identity | `test_configuration_requires_four_distinct_walls_and_five_distinct_roles`, `test_configuration_normalizes_sequences_to_immutable_snapshots`, `test_controller_starts_and_restores_state_from_verified_event_log` in `tests/test_controller_foundation.py` |
| Model calls behind the trusted gateway and budget | Fake provider calls, role budgets, token reservation, tool allowlist | `tests/test_model_roles.py`, `tests/test_hardening.py` |
| Verifier evidence binding | Only verifier-authored, wall/version/attempt-matching verdicts change the queue | `test_breach_requires_a_matching_verifier_event`, `test_attempt_requires_the_item_under_test` in `tests/test_queue_ledger.py` |
| State and control transitions | Configuring → running → reinforcing → running → completed; pause, review, terminate, emergency stop; terminal states final | `tests/test_controller_foundation.py`, `tests/test_isolation.py` |
| Four independent defenders and reinforcement gate | Four defender assessments, gate accept, preservation check, append-only candidate, queue link | `tests/test_reinforcement_lifecycle.py` |
| Preservation and append-then-retest | Source becomes `preserved`; accepted `v+1` is queued behind existing items and retested | `test_reinforcement_link_preserves_source_and_appends_new_version`, `tests/test_lifecycle_acceptance.py` |
| Queue lifecycle | FIFO, single-flight, defer/retry, archive, breach, repeated weakness, cancellation, replay | `tests/test_queue_ledger.py` |
| Needs-review disposition | Scheduling suspends; conclusive verifier result resolves the item on human resume without adding an attempt | `test_needs_review_resume_applies_conclusive_no_breach`, `test_needs_review_resume_archives_after_second_attempt`, `test_needs_review_resume_breach_marks_item_and_allows_reinforcement` |
| Dashboard matches persisted evidence | API projection equals controller queue; rows carry backend `event_id`/`log_ref`/`ts`/`seq`; duplicate delivery idempotent; tamper and malformed snapshots are errors | `tests/test_dashboard_mapping.py`, `tests/test_dashboard_queue.py`, `tests/test_dashboard.py` |
| Full end-to-end lifecycle | Queue → breach → four defenders → gate → append → retest → archive → complete, replayed by a dashboard | `tests/test_lifecycle_acceptance.py::test_full_offline_lifecycle_is_replayable_by_a_dashboard` |
| Isolation and emergency stop | No network/shell integration; emergency-stop drill cancels the queue, blocks every role, and records external shutdown evidence | `tests/test_isolation.py` |
| Live-run plan preflight | Plan shape, placeholder rejection, credential-variable presence, and no secret values in output | `tests/test_preflight.py` |

## 3. Reproduce locally

From the repository root:

```bash
.venv/bin/python -m pytest -q
```

Focused acceptance subset:

```bash
.venv/bin/python -m pytest -q \
  tests/test_queue_ledger.py \
  tests/test_lifecycle_acceptance.py \
  tests/test_dashboard_mapping.py \
  tests/test_dashboard_queue.py \
  tests/test_dashboard.py \
  tests/test_reinforcement_lifecycle.py \
  tests/test_isolation.py
```

The full-offline test asserts the hash chain is valid, event refs and timestamps
are ordered, the queue projection equals the controller snapshot, and all four
defender calls are synthetic.

## 4. Explicit non-claims

- No genuine five-role live run has been performed.
- No provider/model is approved for live use by this record.
- The queue/lifecycle/dashboard contract is signed for the offline scope; that
  signature does not approve a live run or release.
- The dashboard is not a safety decision or authorization authority.
- `controller_budget_stop` is a recorded queue terminal reason, but automatic
  budget-stop state selection is not wired; Block 2 says no automatic run-state
  action is selected on budget exhaustion.
- The live orchestration loop is not attached to the queue API; the acceptance
  test drives the controller explicitly.

## 5. Sign-off record

| Reviewer | Scope | Status |
|---|---|---|
| Ishaan | Queue identity, FIFO order, dashboard view model | ✅ Approved 2026-12-13 |
| Canh | Verified breach, preservation, repeated weakness | ✅ Approved 2026-12-13 |
| Sabooha | Attempt counts, archive, dispositions, terminal reasons | ✅ Approved 2026-12-13 |
| Ishaan + Canh + Sabooha | Queue event contract as a whole | ✅ Approved by all three 2026-12-13 |

The sign-off covers the offline contract only; live-run readiness and release
remain open. See [`../block5/REVIEW_CHECKLIST.md`](../block5/REVIEW_CHECKLIST.md)
for the one-page decision list.
