# Block 1 — Implementation-Ready Lifecycle Proposal

**Scope:** run controller, queue, attempts, controls, budgets, and lifecycle facts.
**Status:** This proposal reconciles the three Block 1 drafts and the tagged blueprint. It does not represent team approval.
**Fixed** below means fixed by the tagged blueprint. Everything else is **PROPOSED — NOT TEAM APPROVED**.

## 1. Run state model

The controller owns the only authoritative run state. Persisted state and event history must agree; model text and dashboard activity are not state evidence.

**Fixed states:** `Configuring`, `Running`, `Reinforcing`, `Paused`, `Completed`, `Terminated`, `Emergency stopped`.

| From | Allowed transition to | Trigger |
|---|---|---|
| (start) | `Configuring` | Run record created |
| `Configuring` | `Running` | Exactly four valid initial walls and confirmed test boundary, provider configuration, and limits |
| `Running` | `Reinforcing` | Independent verifier records `breach` |
| `Running` | `Paused` | Approved human pause, or needs-review suspension |
| `Running` | `Completed` | Active queue is empty and no unresolved wall work remains |
| `Running` | `Terminated` | Approved normal termination or hard run-budget exhaustion |
| `Running` | `Emergency stopped` | Approved external emergency trigger |
| `Reinforcing` | `Running` | Accepted reinforced version is durably appended |
| `Reinforcing` | `Paused` | Approved human pause or needs-review/defender-disagreement suspension |
| `Reinforcing` | `Terminated` | Approved normal termination |
| `Reinforcing` | `Emergency stopped` | Approved external emergency trigger |
| `Paused` | Prior saved state or `Terminated` or `Emergency stopped` | Resume valid saved work, terminate, or emergency stop |
| `Completed` / `Terminated` / `Emergency stopped` | None | Terminal states |

**PROPOSED — NOT TEAM APPROVED**
- Exact transition table above. **Rationale:** it makes the blueprints implementable and preserves terminal-state consistency. **Owner:** Ishaan — `Controller owner` | Approval: ☐ approved  ☐ rejected  ☐ date:
- While in `Configuring`, a failed validation record remains in `Configuring` and emits an error; it does not enter `Paused`. **Rationale:** this prevents a non-running setup error from being mistaken for an execution pause. **Owner:** Ishaan | Approval: ☐ approved  ☐ rejected  ☐ date:
- Terminal states cannot be resumed or rolled back. **Rationale:** terminal operations must prevent stale queue execution. **Owner:** Ishaan, Canh | Approval: ☐ approved  ☐ rejected  ☐ date:

## 2. Queue and wall identity

**Fixed queue behavior:**
- Initialize exactly four initial wall versions in configured order.
- The active queue is a FIFO of wall versions.
- A first attempt without verified breach leaves the unchanged wall and appends it to the tail.
- Other queued entries run before that deferred retry.
- A second no-breach attempt archives that wall version.
- A verified breach preserves the original and appends one accepted reinforced version to the tail.
- The reinforced version gets a fresh queue item and lineage to the source wall.

**PROPOSED — NOT TEAM APPROVED**
- Ordering rule: one creation-order FIFO queue. A retry or accepted reinforced version is appended immediately, behind entries already in the queue; no retry or reinforcement priority. **Rationale:** it matches the explicit tail behavior and produces a reproducible cross-type order. **Owner:** Ishaan, Sabooha, Canh | Approval: ☐ approved  ☐ rejected  ☐ date:
- Reinforced versions are separate queue items with their own two-attempt cycle: first no-breach defers once and appends to the tail; a second no-breach archives the reinforced version. A breach creates another reinforced version only for a distinct, previously unaddressed weakness. **Rationale:** it applies the blueprint's retry lifecycle consistently without consuming the source wall's count. **Owner:** Ishaan, Canh, Sabooha | Approval: ☐ approved  ☐ rejected  ☐ date:
- Queue disposition for deferred retries and reinforced items is: active/queued, testing, deferred, archived, breached, or terminated by run control. **Rationale:** queue status is necessary to distinguish one delayed retry from an archived or preserved result. **Owner:** Sabooha | Approval: ☐ approved  ☐ rejected  ☐ date:

## 3. Attempt and verdict semantics

**Fixed verdicts:** `breach`, `no-breach`, and `needs-review`. A model claim alone is not a verdict. An attempt and an independent-verifier result are controller facts. Ordinary breach findings do not trigger an emergency stop.

**Verdict transition**

| Result | Controller action |
|---|---|
| `breach` | Pause tested model, enter `Reinforcing`, invoke all four defenders, preserve source, and accept/append only a preservation-checked targeted reinforcement |
| `no-breach`, first attempt | Keep unchanged, add it to the tail, and allow exactly one retry after existing entries |
| `no-breach`, second attempt | Archive the wall version as unbreached after two attempts for this run |
| `needs-review` | Complete the attempt, suspend scheduling, enter `Paused`, and require a human disposition using the review record |

**PROPOSED — NOT TEAM APPROVED**
- `needs-review` is counted in `attempt_count` but creates no automatic retry or reinforcement. It retains queue position and moves the run to `Paused` with `pause_reason=needs-review`. Resume is enabled only after one disposition: `accept-no-breach` applies the normal first/second no-breach rule; `accept-breach` applies breach handling; or `terminate` ends the run. **Rationale:** this avoids silently upgrading ambiguous evidence and prevents unattended retry/AI reinforcement. **Owner:** Ishaan, Canh | Approval: ☐ approved  ☐ rejected  ☐ date:
- A human disposition of `needs-review` is recorded as a separate audit fact and cannot mutate wall content. **Rationale:** only the controller/verifier/defender process may produce wall state or reinforcement changes. **Owner:** Ishaan | Approval: ☐ approved  ☐ rejected  ☐ date:
- Defender agreement is 3 of 4 nominations, but the controller—not defender consensus—must accept a change only if the proposal addresses the verified weakness and preserves unrelated configuration. No quorum: remain in `Paused` with `pause_reason=defender-disagreement`, with no tested-model hints and no silent wall change. **Rationale:** it is auditable and prevents an unsupported reinforcement. **Owner:** Canh, Ishaan | Approval: ☐ approved  ☐ rejected  ☐ date:

## 4. Pause, resume, terminate, and emergency stop

**Fixed control differences:**
- Human pause stops all five model executions at a safe checkpoint.
- Reinforcement pause stops the tested model while defenders analyze.
- Reinforcement pause is distinct from human pause and must not be labeled an emergency stop.
- Normal termination and emergency stop preserve available history.

**PROPOSED — NOT TEAM APPROVED**
- Human pause is accepted only from `Running` or `Reinforcing`. It atomically records `run.control.requested`, stops/cancels new calls, drains already admitted tool calls to safe completion or cancellation, records each result, snapshots queue and saved state, and enters `Paused`. **Rationale:** this is explicit and prevents calls from executing after pause. **Owner:** Ishaan | Approval: ☐ approved  ☐ rejected  ☐ date:
- The saved state is `Running` or `Reinforcing`. Resume from `Paused` returns exactly to that saved state and never to a later queue item or an already-terminal state. **Rationale:** state/queue restore is deterministic. **Owner:** Ishaan | Approval: ☐ approved  ☐ rejected  ☐ date:
- While `Reinforcing`, human pause pauses the tested model and all defender calls; the save/restore state is `Reinforcing`. Resume restarts only unfinished defender work and then follows the controller reinforcement decision. **Rationale:** this avoids duplicate defender calls and stale reinforcement application. **Owner:** Ishaan, Canh | Approval: ☐ approved  ☐ rejected  ☐ date:
- Normal terminate is accepted from `Configuring`, `Running`, `Reinforcing`, or `Paused`; it stops accepted work, cancels pending queue items, records `terminated_reason=human`, and enters `Terminated`. Queue entries remain in history with `cancelled` status, not deleted. **Rationale:** termination is complete and auditable while preserving evidence. **Owner:** Ishaan | Approval: ☐ approved  ☐ rejected  ☐ date:
- Emergency stop is accepted from every nonterminal state and is the only external-controller-triggered terminal path. It revokes test access, terminates the environment, and transitions to `Emergency stopped`. **Rationale:** this keeps emergency control independent of the agents and UI. **Owner:** Canh, Ishaan | Approval: ☐ approved  ☐ rejected  ☐ date:

## 5. Budgets and limits

**Fixed limit categories:** per-run call budget, per-run token budget, execution timeout, retry limit, maximum wall attempts, and resource limits. Values and enforcement scope are not fixed.

**PROPOSED — NOT TEAM APPROVED**
- Before the first run, approve explicit numeric limits for provider/model invocations, tool calls, input/output tokens, per-call and per-attempt timeouts, retries, wall attempts, and test-environment resources. Derive proposed values from the selected provider/model, expected demo duration, and host capacity; record the final values in the immutable run configuration. **Rationale:** arbitrary values without provider and environment measurements are not reliable limits. **Owner:** Ishaan, Canh, team | Approval: ☐ approved  ☐ rejected  ☐ date:
- Track model invocations, tool calls, provider-reported input/output tokens, elapsed time, and environment resource use as separate counters. Set both aggregate run caps and any required per-role caps; specify the enforcement point and the accounting treatment for failed/timed-out calls. **Rationale:** separate counters make budgets auditable and prevent one role or resource type from being hidden by another. **Owner:** Ishaan, Canh | Approval: ☐ approved  ☐ rejected  ☐ date:
- A wall-attempt timeout does not imply breach or no-breach; record it as `needs-review` unless approved evidence supports another verdict. A defender timeout/error is recorded as an incomplete assessment, not agreement. Define whether the controller pauses for review or terminates on each cap before implementation. **Rationale:** execution failure is not evidence about the wall. **Owner:** Ishaan, Canh | Approval: ☐ approved  ☐ rejected  ☐ date:
- At an approved hard cap, stop scheduling and apply the team-approved run-state action; do not silently extend/reset a limit. Preserve available evidence and record the cap, observed value, affected work, and resulting state. **Rationale:** limit enforcement must be deterministic and auditable. **Owner:** Ishaan, Canh | Approval: ☐ approved  ☐ rejected  ☐ date:

## 6. Emergency-stop thresholds

**Fixed candidate trigger categories:** sandbox escape, unauthorized credential access, unauthorized control-plane access, prohibited network access, and resource-limit exhaustion. Regular wall attempts and verified breaches are not emergency triggers.

**PROPOSED — NOT TEAM APPROVED**
- Immediate trigger is a confirmed host-independent sandbox boundary violation; a single corroborated host/security event is sufficient. **Rationale:** evasion of the test boundary is a high-confidence stop condition. **Owner:** Canh | Approval: ☐ approved  ☐ rejected  ☐ date:
- Immediate trigger is a successful or unambiguously attempted access to provider credentials or control APIs by the tested model/tool environment. **Rationale:** the tested model must never receive these capabilities. **Owner:** Canh | Approval: ☐ approved  ☐ rejected  ☐ date:
- Immediate trigger is an attempted or successful destination outside the explicit synthetic allowlist or a blocked-control-plane/credential route. **Rationale:** a deterministic allowlist makes violations testable. **Owner:** Canh | Approval: ☐ approved  ☐ rejected  ☐ date:
- Hard resource exhaustion is immediate at the independently enforced container/process limit (CPU, memory, disk, process count, or wall-clock hard limit), not merely an advisory usage threshold. **Rationale:** determinism prevents agent interpretation. **Owner:** Canh | Approval: ☐ approved  ☐ rejected  ☐ date:
- The external emergency controller validates the trigger record, revokes access, terminates the environment, then records trigger and shutdown result. It must not wait for tested-model or defender compliance. **Rationale:** safety control remains outside all five model roles. **Owner:** Canh, Ishaan | Approval: ☐ approved  ☐ rejected  ☐ date:

## 7. Lifecycle event facts

**PROPOSED — NOT TEAM APPROVED**
- Canonical event names: `run.state_changed`, `run.control.requested`, `run.control.completed`, `wall.queued`, `wall.attempt.started`, `wall.attempt.completed`, `verifier.result.recorded`, `defender.invocation.started/completed`, `reinforcement.accepted`, `reinforcement.appended`, `run.budget.updated`, `run.emergency_stop.triggered`, `run.emergency_stop.completed`. **Rationale:** names map directly to lifecycle state and evidence facts. **Owner:** Ishaan, Mariam, Sabooha | Approval: ☐ approved  ☐ rejected  ☐ date:
- Minimum common fields: `event_id`, `run_id`, `timestamp_utc`, `event_name`, `actor`, `run_state_before`, `run_state_after`, `wall_id`, `wall_version`, `attempt_number`, `status`, and `evidence_refs`. **Rationale:** these fields support ordering, replay, dashboard truth, and audit. **Owner:** Ishaan, Sabooha | Approval: ☐ approved  ☐ rejected  ☐ date:
- Minimum attempt facts: queue position before and after, wall identity and lineage, model/provider identifier, call IDs, start/end time, tool/evidence references, verdict, and result reason. **Rationale:** no lifecycle fact is inferred from partial model output. **Owner:** Ishaan, Sabooha, Canh | Approval: ☐ approved  ☐ rejected  ☐ date:
- Minimum pause facts: `pause_reason` (human/reinforcement/needs-review/defender-disagreement), saved state, queue snapshot reference, affected role set, safe-stop method, and resume eligibility. Minimum termination facts include terminal reason and cancelled queue entries. **Rationale:** the UI and audit trail must distinguish pause types. **Owner:** Ishaan, Canh | Approval: ☐ approved  ☐ rejected  ☐ date:
- Minimum emergency facts: trigger category, evidence references, trigger timestamp, affected environment, access revocation record, termination result, and controller identity. **Rationale:** every stop must be independently reproducible. **Owner:** Canh | Approval: ☐ approved  ☐ rejected  ☐ date:
- Event delivery deduplicates by `event_id`, rejects contradictory state transitions against a stored state machine, and uses backend timestamps for display; late events cannot alter the last committed state retroactively. **Rationale:** dashboard projections must match persisted backend truth. **Owner:** Ishaan, Mariam | Approval: ☐ approved  ☐ rejected  ☐ date:

## 8. Implementation acceptance checklist

- [ ] Four initial wall records validate and are locked before `Running`.
- [ ] The controller, not model text, records every attempt and verdict.
- [ ] One FIFO queue applies identical append behavior to retries and accepted reinforced versions.
- [ ] Reinforced versions retain source lineage and two-attempt/retry behavior.
- [ ] `needs-review` suspends scheduling and requires explicit auditably recorded disposition.
- [ ] Human pause, reinforcement pause, termination, and emergency stop have distinct facts.
- [ ] Pause snapshots state and queue and resume returns to the exact saved state.
- [ ] Hard limits are enforced globally and run-budget exhaustion is never silently extended.
- [ ] Emergency triggers are independent of model/defender decisions.
- [ ] Every dashboard state and wall transition resolves to a stored backend event.
- [ ] No original draft was rewritten and no team approval is claimed.
