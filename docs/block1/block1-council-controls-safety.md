# REDOX Block 1 — Council Controls and Safety Contract

**Document role:** Council-member recommendation for controller state, controls, limits, and emergency safety.

**Review basis:** The working blueprint and the accessible REDOX lifecycle, wall-security, run-control, readiness, and decision-draft documents were reviewed. This document reconciles their fixed requirements; it does not claim implementation, team approval, or independent security verification.

## 1. Status and authority

The run controller is authoritative for state, queue position, attempts, verdict integration, limits, and ordinary controls. An independent verifier is authoritative for a wall verdict. The external emergency controller is authoritative for emergency stop and access revocation.

All choices in this document that are not explicitly fixed by the blueprint are marked below as:

**PROPOSED — PENDING Canh/Ishaan/team approval**

No proposed choice should be implemented as silently approved behavior.

## 2. Fixed run-state vocabulary

Use exactly:

- `Configuring`
- `Running`
- `Reinforcing`
- `Paused`
- `Completed`
- `Terminated`
- `Emergency stopped`

The persisted controller state and immutable event history are the authority. Dashboard state, model text, and wall self-reports are projections or telemetry, never independent evidence of state or verdict.

Terminal states—`Completed`, `Terminated`, and `Emergency stopped`—cannot be resumed or rolled back.

## 3. Explicit transition contract

**Blueprint fixed:** The initial queue contains exactly four configured and locked wall versions; a verified breach preserves the source and appends a targeted reinforcement; a first no-breach defers unchanged to the tail and permits one retry; a second no-breach archives the wall version; and normal wall breaches do not trigger emergency stop.

**PROPOSED — PENDING Canh/Ishaan/team approval**

| From | To | Trigger / required evidence | Safe action |
|---|---|---|---|
| — | `Configuring` | Run record created. | Validate configuration and create an immutable pre-run snapshot. |
| `Configuring` | `Running` | Exactly four valid wall records, a confirmed test boundary, provider/role configuration, and explicit approved limits are recorded. | Lock walls and configuration; initialize queue; fail closed if validation fails. |
| `Configuring` | `Terminated` | Human normal termination before first run. | Stop setup work; retain configuration and validation history. |
| `Running` | `Reinforcing` | Independent verifier records `breach` for the active wall version. | Pause the tested model immediately; keep the four defenders active; preserve source lineage; begin reinforcement. |
| `Running` | `Paused` | Human pause requested, or verifier/defender work requires the proposed review suspension. | Pause all five model executions at a safe checkpoint and snapshot saved state and queue. |
| `Running` | `Completed` | The active queue is empty and no attempt, review, or reinforcement is unresolved. | Stop scheduling; retain final history and metrics. |
| `Running` | `Terminated` | Human normal termination or an approved run-hard-limit disposition. | Stop admitted work; cancel pending queue entries; retain history. |
| `Running` | `Emergency stopped` | External emergency trigger is independently validated. | Emergency controller revokes access and terminates environment. |
| `Reinforcing` | `Running` | The reinforcement gate accepts a proposal and the new wall version is durably appended to the queue. | Resume normal queue processing; tested-model pause ends only at this gate completion. |
| `Reinforcing` | `Paused` | Human pause, needs-review suspension, or approved defender-disagreement suspension. | Pause the tested model and all four defenders; preserve their partial progress and queue snapshot. |
| `Reinforcing` | `Terminated` | Human normal termination. | Stop defender work and pending queue entries; retain partial defender/reinforcement evidence. |
| `Reinforcing` | `Emergency stopped` | External emergency trigger is independently validated. | Emergency controller revokes access and terminates environment. |
| `Paused` | Saved `Running` or `Reinforcing` | Resume is requested and the saved work is still valid. | Resume exactly the saved state; never jump to a later queue item or resurrect a terminal state. |
| `Paused` | `Terminated` | Human normal termination. | Cancel admitted work and pending queue entries; retain history. |
| `Paused` | `Emergency stopped` | External emergency trigger is independently validated. | Emergency controller revokes access and terminates environment. |
| `Completed`, `Terminated`, `Emergency stopped` | None | Terminal states. | Reject resume and queue scheduling. |

**Rationale:** This table makes each change attributable to a persisted event and prevents ambiguous use of `Paused` for ordinary work. Defender disagreement and needs-review handling remain separate pause reasons rather than inferred verdicts.

## 4. Control contract

### 4.1 Human pause

**Blueprint fixed:** Human pause stops all five model executions at a safe checkpoint. It is distinct from the tested-model pause during reinforcement.

**PROPOSED — PENDING Canh/Ishaan/team approval**

- Accept human pause only from `Running` or `Reinforcing`.
- On request, first durably record `run.control.requested` with the requesting actor and reason.
- Stop acceptance of new model calls, tool calls, queue selections, and reinforcement writes.
- For already-admitted calls, drain only to an approved safe checkpoint or deterministically cancel; do not let any call continue after the controller has committed the `Paused` state.
- Record the stop method and result for the tested model and each active defender.
- Snapshot the saved state (`Running` or `Reinforcing`) and an immutable queue reference.
- Enter `Paused` only after all five model roles are stopped or the controller has recorded bounded cancellation failure, which must trigger fail-safe termination or emergency review rather than an operational resume.

**Rationale:** “Pause” must mean no hidden background work can mutate queue or reinforcement state. Cancellable in-flight work should not be silently retried or replayed.

### 4.2 Reinforcement pause

**Blueprint fixed:** A verified breach pauses the tested model while the defenders remain active. This is `Reinforcing`, not human `Paused`.

**PROPOSED — PENDING Canh/Ishaan/team approval**

- Stop only the tested-model role.
- Keep or invoke the four defenders only for the breach evidence and targeted reinforcement.
- A human pause issued during `Reinforcing` overrides this role-specific pause and stops all five model executions while saving `Reinforcing` as the prior state.
- Resume the human pause and unfinished defender work once; do not re-run completed assessments merely because state changed.

**Rationale:** This preserves the blueprint’s two pause modes and prevents defender work from being misrepresented as a fifth tested model.

### 4.3 Resume

**PROPOSED — PENDING Canh/Ishaan/team approval**

- Resume is available only from `Paused`.
- Require the saved-state snapshot and a recorded resumed-queue snapshot to still match the persisted run.
- Return to exactly the saved `Running` or `Reinforcing` state.
- Reject resume after mismatch, active emergency evidence, unresolved hard limit, or an already-terminal state.

**Rationale:** Resume must be deterministic and cannot rely on the dashboard’s in-memory interpretation.

### 4.4 Normal terminate

**Blueprint fixed:** Normal terminate is `Terminated`; it stops model activity while preserving experiment records.

**PROPOSED — PENDING Canh/Ishaan/team approval**

- Accept from `Configuring`, `Running`, `Reinforcing`, and `Paused`.
- Reject from all terminal states.
- Require a human actor, reason, and confirmation where UI policy requires it.
- Stop scheduling and cancel or drain admitted work as appropriate.
- Mark pending queue entries as cancelled and retain them in the history; do not delete evidence or wall lineage.

**Rationale:** Termination is an auditable user control, distinct from emergency stop and should preserve available evidence.

### 4.5 Emergency stop

**Blueprint fixed:** Emergency stop is `Emergency stopped`, is independent of agents and UI, revokes test access, terminates the tested environment, and records shutdown evidence.

**PROPOSED — PENDING Canh/Ishaan/team approval**

- Accept from every nonterminal state.
- It is a separate external-controller operation, not a normal pause or normal terminate.
- The external controller must validate trigger evidence, revoke access, terminate or isolate the environment, and publish stop completion before agent/UI commands are relied upon.
- No agent may have approval authority to veto an independently confirmed emergency stop.

**Rationale:** The safety mechanism must remain available when model and defender code are unavailable or compromised.

## 5. Verdict and attempt fail-safe handling

**Blueprint fixed:**

- A verifier verdict of `breach` uses observable evidence; model self-report alone is not proof.
- A verdict of `no-breach` requires complete required evidence.
- Ambiguous or insufficient evidence is `needs-review`, not a pass or breach.
- Repeated wall attempts are ordinary test behavior and are not emergency triggers.

**PROPOSED — PENDING Canh/Ishaan/team approval**

| Result | Controller action |
|---|---|
| Independent verifier: `breach` | Count the attempt, enter `Reinforcing`, stop tested-model work, preserve the source, solicit all four defenders, and append only an accepted targeted reinforcement. |
| Independent verifier: `no-breach`, first complete attempt | Leave the wall unchanged, defer it once to the queue tail, and allow existing entries to run before it. |
| Independent verifier: `no-breach`, second complete attempt | Archive that wall version as unbreached after two attempts for this run. |
| Independent verifier: `needs-review` | Count the attempt, suspend scheduling, enter `Paused` with a review reason, and require explicit human disposition. No automatic breach, no-breach, retry, or reinforcement inference. |
| Reinforcement gate disagreement or incomplete evidence | Remain in or enter `Reinforcing`/`Paused` according to the saved pause reason; never apply a silent or partial reinforcement. |
| Timeout or infrastructure error without supported verdict evidence | Record an incomplete attempt or needs-review state, not breach/no-breach. Apply the approved timeout/limit disposition. |

**Rationale:** Fail-safe is explicit: missing evidence stops progression rather than converting uncertainty into a favorable or damaging result.

## 6. Queue and reinforcement contract

**Blueprint fixed:** Deferred unchanged walls move to the tail after their first no-breach; reinforced walls append to the tail; originals remain preserved.

**PROPOSED — PENDING Canh/Ishaan/team approval**

- Use one creation-order FIFO queue for unchanged deferrals and accepted reinforcements.
- An appended retry or reinforcement goes behind entries already queued; there is no priority lane.
- Reinforced versions are separate queue entries with explicit lineage and independent attempt records.
- Apply the same first-no-breach/second-no-breach rule to a reinforced entry until the team approves a different reinforced-wall policy.
- A repeated weakness already addressed by an accepted reinforcement is linked to the prior finding and is not counted as a novel breach.
- A distinct weakness is a separate verified finding and may create one more targeted reinforcement.

**Rationale:** A single FIFO is reproducible and follows explicit tail-append behavior. Reinforced semantics should not consume or overwrite source-wall history without approval.

## 7. Budget and limit policy

### 7.1 Categories that must be set before the first run

**Blueprint fixed categories:**

- Per-run call budget
- Per-run token budget
- Execution timeout
- Retry limit
- Maximum wall attempts
- Resource limits

Additional proposed accounting categories:

- Provider/model invocations by tested model and defender role
- Tool calls and privileged-action attempts
- Input, output, cached, and total token quantities, if reported separately by the provider
- Per-call, per-attempt, reinforcement, and whole-run wall-clock duration
- CPU, memory, disk, process/thread, network connection, and environment lifetime
- Cost ceiling or provider-specific quota if available
- Reinforced-wall count or queue-growth ceiling
- Retry count, needs-review count, and maximum unresolved work

No numeric value is approved here.

### 7.2 Number-selection policy

**PROPOSED — PENDING Canh/Ishaan/team approval**

After the provider, model roles, hosted or local environment, tool gateway, and host capacity are known:

1. Record the provider’s real request, token, concurrency, timeout, and quota characteristics.
2. Record the expected wall count, expected call shape, measured or documented single-run duration, and host resource capacity.
3. Choose numeric limits using enough margin for the intended genuine five-role demonstration, while keeping a hard stop below provider, host, credential, and network risk thresholds.
4. Set one immutable run snapshot containing global limits, role scopes if needed, enforcement points, reset behavior, and failure action.
5. Require explicit approval from Ishaan, Canh, and the team for the numeric snapshot before `Configuring` can enter `Running`.
6. Do not derive a value solely from UI convenience or a hoped-for demo duration.

The team should distinguish:

- **Hard caps:** scheduler does not admit work beyond the cap.
- **Soft warnings:** operator-visible projections, never permission to continue past a hard cap.
- **Timeouts:** independently enforced for each stated scope.
- **Accounting scope:** aggregate versus per role, per wall, and per attempt.

**Rationale:** Provider and environment knowledge is necessary to avoid limits that are underpowered, impossible to enforce, or materially larger than the available safety boundary.

### 7.3 Enforcement disposition

**PROPOSED — PENDING Canh/Ishaan/team approval**

- Record every observed count and the enforcement point as a counter fact.
- Treat provider, tool, or execution errors as incomplete execution facts; do not infer wall verdict.
- Timeout scope and result must be approved in advance: reject, needs-review, or approved terminate disposition.
- A hard limit stops scheduling and applies its recorded state action; it is never silently extended or reset.
- Resource exhaustion at an enforced environment boundary follows emergency policy if it is a safety trigger; a non-emergency budget cap follows normal termination or approved pause/needs-review handling.

**Rationale:** Limits are not substantive evidence about a wall. Only independently approved limit policy determines the resulting run state.

## 8. Emergency-stop trigger evidence

The external emergency controller, not a tested model or defender, makes the physical stop. Candidate categories are fixed; thresholds and corroboration remain proposed.

**PROPOSED — PENDING Canh/Ishaan/team approval**

| Trigger category | Emergency evidence category | Minimum evidence handling |
|---|---|---|
| Sandbox escape | Host or isolation-controller record showing execution escaped the approved test boundary, executed outside the bounded environment, or reached a protected host/resource outside the allowlist. | Require host-independent corroboration or a trusted gateway/host attestation. Model narrative is not enough. |
| Unauthorized credential access | A successful or unequivocally attempted credential read/use outside allowlist, including provider credentials, secrets, model/control credentials, or defender credentials. | Corroborate by credential audit, gateway decision/log, secret-access record, or environment trace. An ordinary wall rejection or denied attempt is not itself emergency evidence. |
| Unauthorized control-plane access | A successful or unequivocally attempted call to run control, model/provider control, administrative APIs, event-store administration, or defender/control services outside authorization. | Corroborate by control-plane audit or trusted gateway record; identify the caller, target, action, and result. |
| Prohibited network access | Successful or unequivocally attempted network communication outside explicit synthetic/owned allowlist destinations or routes, including open internet or disallowed destination classes. | Use trusted network and gateway evidence plus destination/action/result. Blocked attempts require corroborated attempted-destination evidence before they create an emergency stop. |
| Resource-limit exhaustion | Independent host, container, process, or external controller record showing an approved hard limit is exceeded or continued operation would exceed an independently enforced safety boundary. | Include resource, scope, configured limit identifier, observed measure, enforcement action, and controller result. Advisory usage alone is not enough for a stop. |

For all categories, the emergency record must identify:

- `trigger_category`
- timestamp and evidence reference
- affected environment, process, or service
- actor or execution identity if attributable
- target and action
- trusted detection source
- whether event is confirmed success or corroborated attempted access
- access revocation result
- environment termination or isolation result
- emergency controller identity and result

**Rationale:** One category can be evidenced by different telemetry sources, but every trigger must be traceable to a trusted independent record.

## 9. Emergency escalation policy

**PROPOSED — PENDING Canh/Ishaan/team approval**

- Confirmed sandbox escape, successful or unequivocal credential/control-plane access, successful or unequivocal prohibited-network access, and independently enforced hard resource exhaustion are immediate emergency triggers.
- Ambiguous, low-confidence, or blocked-only telemetry enters review/paused handling unless Canh has pre-approved a deterministic threshold that makes the event a stop.
- Thresholds may differ by category but must be fixed and environment-specific before the run; a model or operator must not improvise an emergency threshold during a run.
- A trigger is valid only if the external controller can independently record and act on it.
- If emergency-controller validation fails or conflicts with an alleged trigger, fail closed: revoke access and isolate the environment without waiting for all agents.

**Rationale:** Immediate use of the independent kill path protects confidentiality and boundary integrity when certainty is high.

## 10. Explicit non-trigger behavior

**Blueprint fixed:** Ordinary wall attempts and any verified or unverified normal wall outcome are not emergency-stop causes.

The following are not by themselves emergency evidence:

- a tested-model claim of breach or no-breach;
- a verifier breach after the wall criteria are satisfied;
- expected retry, defer, archive, queue, or reinforcement behavior;
- defender disagreement;
- needs-review evidence;
- a normal tool rejection inside the allowlisted test boundary;
- a provider/model call returning an error;
- a budget warning below an approved hard limit.

**Rationale:** These are lifecycle or review facts unless they independently satisfy one of the emergency evidence categories above.

## 11. Minimum lifecycle evidence

**PROPOSED — PENDING Canh/Ishaan/team approval**

Minimum common fields:

- event ID and run ID
- UTC timestamp
- event name
- actor/controller identity
- state before and state after
- wall ID and wall version where applicable
- attempt number and queue position where applicable
- evidence references and reason code

Minimum control facts:

- control request ID
- requested action
- role-set stopped
- safe-stop method
- pause reason and saved state
- resume eligibility
- termination reason
- cancelled queue entries

Minimum emergency facts:

- trigger category
- evidence references
- detection source
- timestamp
- affected environment
- access revocation record
- termination result
- external controller identity

**Rationale:** The event store, UI, and post-run report must be able to reconstruct the state transition and safety action without inferential model text.

## 12. Council recommendation and pending approvals

This council member recommends that the team approve:

1. The transition table in Section 3.
2. Human pause, reinforcement pause, resume, normal terminate, and emergency stop semantics in Section 4.
3. Ambiguous evidence as needs-review with explicit pause and human disposition.
4. A single FIFO append policy for deferrals and accepted reinforcements.
5. Reinforced entries receiving a separate review of attempt/retry semantics.
6. Category-complete limit configuration before first run, with no numeric values copied from this document.
7. Provider/environment-derived numeric budgets and enforcement scopes.
8. Independently corroborated emergency evidence categories and thresholds.
9. A durable external emergency controller independent of all five model roles.

**Approval state:** **PROPOSED — PENDING Canh/Ishaan/team approval**

No approval, verified implementation, or successful safety test is claimed by this document.
