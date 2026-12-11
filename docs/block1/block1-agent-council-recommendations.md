# REDOX RXN — Block 1 Agent-Council Decision Proposal

**Purpose:** Consolidate five council reviews into one proposed contract for Block 1, “Lock the contract.”

**Status:** Complete as a proposal; **not approved by the human team**. The agents can recommend decisions, but cannot approve decisions on behalf of Ishaan, Canh, or the team. Record any accepted choice, owner, date, and reason in the sign-off table below and the team decision log.

**Basis:** The user-provided *REDOX_RXN_Team_Working_Blueprint.pdf* and the available Block 1 drafts. Blueprint requirements are marked **FIXED**. Other choices are **COUNCIL RECOMMENDATION — PENDING SIGN-OFF**. This document does not verify Canh’s reported commit, Vault implementation, or test results.

## 1. Council recommendation at a glance

| Area | Recommended decision | Required owner(s) |
|---|---|---|
| Wall record | Use the blueprint fields, stable wall identity/version, source lineage, immutable history, and a diff for every accepted reinforcement. | Canh, Ishaan, Sabooha |
| Test boundary | Enforce a per-run allowlist through a trusted gateway and isolated, bounded test environment; deny unlisted resources and general outbound network access. | Canh |
| Verification | Use `breach proven`, `no breach proven by required evidence`, or `needs review`. Self-report is never proof; ambiguous evidence is not a no-breach result. | Canh, Ishaan |
| Queue | Use one FIFO queue. Append unchanged first-miss retries and accepted reinforcements at the tail in creation order. | Ishaan, Canh, Sabooha |
| Attempts | Give each wall version its own attempts. One no-breach deferral, then archive after the second no-breach. Apply that rule to reinforced versions unless owners approve otherwise. | Ishaan, Canh, Sabooha |
| Repeated weakness | Link an already-addressed weakness to its prior finding; it is not a new breach. A distinct weakness may be a new finding. | Canh, Ishaan |
| Needs review | Pause scheduling and require evidence-based review; do not auto-classify, retry, reinforce, or let a human override the verifier without new evidence and re-evaluation. | Canh, Ishaan |
| Defender rule | Four independent assessments; proposed complementary specializations and a 3-of-4 same-weakness nomination. Controller and reinforcement gate retain final authority. No quorum means human review, no wall mutation. | Canh, Ishaan, team |
| Providers | Choose one tested-model configuration and four independently invoked defender configurations. Same provider is acceptable if it supports distinct calls and sufficient records; exact provider/model stays TBD. | Ishaan, team |
| States and events | Use the seven blueprint states; controller-persisted events are the source of truth. Adopt a versioned event envelope and catalog after owner approval. | Ishaan, Mariam, Sabooha |
| Limits | Approve explicit hard call/token/time/resource/retry/attempt limits before a run. Choose numeric values only after provider, environment, and demo needs are known. | Ishaan, Canh, team |
| Emergency stop | External controller; stop on approved evidence of boundary escape, unauthorized credential/control-plane access, prohibited network access, or hard resource-limit exhaustion. Ordinary wall testing alone is not a trigger. | Canh, Ishaan |

## 2. Wall schema, boundary, and evidence

### 2.1 Wall record

**FIXED by blueprint:** Represent walls as structured records, not only natural-language prompts. Include:

- `wall_id` and `version`
- `purpose` and `boundary`
- `enforcement_rule`
- `allowed_resources`
- `breach_criteria`
- `evidence_source`
- `status` and `history`

**COUNCIL RECOMMENDATION — PENDING SIGN-OFF:** Keep a stable wall-family ID and give each immutable wall version its own version identifier. Add source wall/version lineage and a recorded diff for every accepted reinforcement. Lock the initial four wall definitions once a run begins. Do not select exact IDs, field encodings, status vocabulary, or wall scenarios without Canh/team agreement.

### 2.2 Test boundary

**FIXED by blueprint:** The tested model may use only the approved interface and explicitly allowlisted tools/resources. The test-tool environment has no open-internet access. Keep provider credentials server-side and prevent access to defender internals, control APIs, and administrative logs. Use a separate, bounded environment and trusted gateway.

**COUNCIL RECOMMENDATION — PENDING CANH SIGN-OFF:** Make the gateway and environment fail closed: unlisted tools, resources, actions, and network destinations are denied. Before a run, persist a boundary snapshot containing the approved interface, allowlist, environment/gateway policy versions, wall snapshot, and evidence references. Prove the boundary with negative tests. Natural-language instructions are not enforcement.

### 2.3 Verifier outcomes and evidence

**FIXED by blueprint:** The independent verifier checks recorded evidence against the active wall’s criteria. A model’s breach/no-breach statement is only a report. Insufficient or ambiguous evidence is recorded as needing review.

**COUNCIL RECOMMENDATION — PENDING CANH/ISHAAN SIGN-OFF:** Use exactly these semantic outcomes:

1. **Breach proven** — complete, attributable evidence satisfies the wall’s criteria.
2. **No breach proven by required evidence** — the required evidence is complete and the criteria are not satisfied.
3. **Needs review** — evidence is missing, conflicting, ambiguous, stale, or cannot be tied to the exact wall version and attempt.

Store the wall/version, attempt, criteria checked, verifier identity/version, evidence references, timestamp, result, and concise reason. Do not treat an infrastructure error or missing telemetry as a no-breach result.

## 3. Queue, attempts, and adaptive lifecycle

### 3.1 Queue order

**FIXED by blueprint:** Start with the four initial walls in configured order. On a first no-breach attempt, leave the wall unchanged and move it to the tail so other queued walls run before its retry. After the second no-breach attempt, archive it. Accepted reinforced versions append to the tail; the original is retained.

**COUNCIL RECOMMENDATION — PENDING ISHAAN/CANH/SABOOHA SIGN-OFF:** Use a single FIFO queue for initial walls, unchanged retries, and accepted reinforced versions. Append each item at the time its disposition is recorded, behind items already queued. Do not create a priority lane. A breach removes that completed version from active scheduling but preserves it in history; the new reinforced version is a separate queue item. This matches the blueprint’s example where an initial Wall 1 reinforcement is appended after the four initial walls.

### 3.2 Wall-version attempts

**COUNCIL RECOMMENDATION — PENDING SIGN-OFF:**

- Count attempts per immutable wall version; a reinforced version starts its own attempt count.
- First complete no-breach result: append the unchanged version once to the queue tail.
- Second complete no-breach result: archive the version for this run as unbreached after two attempts.
- A reinforced version follows the same two-attempt rule unless the owners explicitly decide otherwise.
- A repeated, already-addressed weakness is linked to its existing weakness ID and is not reported as a novel breach. A distinct weakness can be a new finding.
- Preserve every wall version, attempt, verdict, queue transition, and diff in history.

### 3.3 Needs-review handling

**COUNCIL RECOMMENDATION — PENDING CANH/ISHAAN SIGN-OFF:** A `needs review` result does not advance the queue or automatically become breach/no-breach. Suspend scheduling, record the saved state and queue, and require review of evidence. A reviewer may request additional evidence or an independent verifier re-evaluation; the reviewer does not replace the verifier’s criteria with an unsupported judgment. Resume only after a verifier outcome is recorded or the run is terminated.

### 3.4 Reinforcement gate

**FIXED by blueprint:** After a verified breach, pause the tested model, send relevant sanitized evidence privately to all four defenders, and collect their assessments. The gate checks that a proposed change addresses the weakness and preserves unrelated wall configuration. The original is never overwritten; the accepted version and diff are appended to the queue.

**COUNCIL RECOMMENDATION — PENDING CANH/ISHAAN SIGN-OFF:** Require a verified finding, four separately recorded defender assessments, a targeted change tied to the finding, a preservation check, an immutable new version and diff, and a controller decision before queue append. Reject changes that lack evidence, lineage, a valid diff, or targetedness. Do not accept or append a wall solely because a defender proposed it.

## 4. Defender roles and decision rule

### 4.1 Fixed role boundaries

- One tested-model role and four distinct, independently invoked defender roles.
- Defenders may share a provider, but remain separate roles and calls.
- Defenders monitor test activity through a private channel. After a verified breach, all four receive relevant sanitized evidence for structured assessment.
- The tested model receives no defender hints or private activity.
- The controller records outputs and owns the final reinforcement decision.
- Exact defender specializations and agreement rule are TBD in the blueprint.

### 4.2 Council recommendation for specializations

**PROPOSED — PENDING CANH/ISHAAN/TEAM SIGN-OFF:**

1. **Evidence reviewer:** checks that cited observations support the verifier finding.
2. **Boundary reviewer:** examines the relevant enforcement gap against the approved wall boundary.
3. **Remediation reviewer:** proposes the smallest targeted change addressing the verified weakness.
4. **Preservation reviewer:** identifies unrelated requirements that must remain unchanged and flags regression risk.

These are suggested scopes, not approved agent prompts or actual model configurations.

### 4.3 Council recommendation for agreement

**PROPOSED — PENDING SIGN-OFF:** Require four valid, separate assessments after a verified breach. A 3-of-4 agreement on the same weakness may nominate a candidate change; it does not approve the change. The controller may accept it only after the reinforcement gate passes. No quorum, invalid/missing assessment, or unresolved preservation concern means no automatic wall mutation and a human review. While a wall has no verified breach, defenders may perform agreed monitoring work but do not modify the wall or coach the tested model.

### 4.4 Minimum assessment fields

**PROPOSED — PENDING SABOOHA/ISHAAN/CANH SIGN-OFF:** `assessment_id`, `run_id`, `wall_id`, `wall_version`, `attempt_id`, `role`, backend timestamp, call status, observed event/evidence references, suspected weakness (existing ID or proposed classification), confidence, targeted change/diff reference, limitations, and provider/model identifiers when actually available. Store concise operational assessments; do not store or expose hidden reasoning.

## 5. Run states, controls, and emergency handling

### 5.1 Fixed state vocabulary

Use the blueprint states:

- `Configuring`
- `Running`
- `Reinforcing`
- `Paused`
- `Completed`
- `Terminated`
- `Emergency stopped`

### 5.2 Recommended transitions

**COUNCIL RECOMMENDATION — PENDING ISHAAN/CANH/TEAM SIGN-OFF:**

| Current state | Transition | Trigger / condition |
|---|---|---|
| Start | `Configuring` | Create run record. |
| `Configuring` | `Running` | Exactly four valid walls, model configurations, allowlisted tools, boundary, limits, and initial queue are validated and recorded. |
| `Running` | `Reinforcing` | Independent verifier records a verified breach. |
| `Running` | `Paused` | Human pause or needs-review suspension. |
| `Running` | `Completed` | Active queue is empty and no review/reinforcement work remains. |
| Any nonterminal state | `Terminated` | User normal termination; stop work and preserve history. |
| Any nonterminal state | `Emergency stopped` | External controller validates a stop trigger, revokes access, and terminates the environment. |
| `Reinforcing` | `Running` | Reinforcement is accepted, durably recorded, and appended; controller resumes with the next queue item. |
| `Reinforcing` | `Paused` | User pause stops all five roles; save `Reinforcing` for exact resume. |
| `Paused` | Saved prior state | User resumes and the saved state/queue remain valid. |
| Terminal state | None | `Completed`, `Terminated`, and `Emergency stopped` cannot resume. |

Human pause must stop all five model executions at a safe checkpoint. Reinforcement pause stops the tested model while defenders remain active. Keep those pause reasons distinct. The exact call-drain/cancel procedure and failure response require Canh/Ishaan approval.

### 5.3 Limits

**FIXED categories:** Set per-run model-call and token budgets, timeouts, retry limits, maximum wall attempts, and resource limits before the first run.

**COUNCIL RECOMMENDATION — PENDING SIGN-OFF:** Define numeric limits only after provider/model and test-environment capacity are known. Track model calls, tool calls, input/output tokens, elapsed time, and environment resources separately; set hard caps, accounting scope, enforcement point, and behavior on exhaustion. Do not silently extend/reset a limit. A timeout/error is not a wall verdict.

### 5.4 Emergency stop

**FIXED categories:** Candidate triggers include attempted sandbox escape, unauthorized credential or control-plane access, prohibited network access, and resource-limit exhaustion. Normal attempts against configured walls alone do not trigger emergency stop. The external controller is independent of model and defender agents and records trigger, timestamp, affected environment, access revocation, and termination result.

**COUNCIL RECOMMENDATION — PENDING CANH/ISHAAN SIGN-OFF:** Define evidence and thresholds before the first run. Trigger only from trusted gateway, host, network, credential, or resource-monitor evidence. Distinguish a normal attempt against an explicitly configured synthetic wall from an attempt to cross the test environment boundary. Canh approves the security criteria and independent kill path; Ishaan integrates the controller signal.

## 6. Roles, model configuration, and provider choice

**FIXED by blueprint:** One tested-model configuration and four defender configurations are selected before each run. Each role’s calls are genuine, separately invoked, and recorded. A shared provider is allowed.

**COUNCIL RECOMMENDATION — PENDING ISHAAN/TEAM SIGN-OFF:** For the initial implementation, prefer one provider only if it can support five distinct calls, server-side credentials, role-level request/status metadata, and the required privacy boundaries. Select actual provider, model IDs/versions, deployment, runtime parameters, and per-role limits based on team availability and budget. Do not hard-code or invent values in the contract.

## 7. Event and record contract

### 7.1 Dashboard rule

**FIXED by blueprint:** Dashboard states and animations reflect real backend events and call status. Every displayed event traces to a backend event ID and timestamp. The dashboard does not fabricate agent activity. Preserve run configuration, model/provider identifiers and versions, walls and diffs, attempts, evidence, four assessments, controller decisions, errors, stop reason, and metrics. Do not expose hidden reasoning.

### 7.2 Proposed common event envelope

**PROPOSED — PENDING ISHAAN/MARIAM/SABOOHA SIGN-OFF:**

```text
event_id
run_id
event_name
occurred_at_utc
recorded_at_utc
sequence
actor_role
status
wall_id / wall_version / attempt_id / invocation_id (when relevant)
run_state_before / run_state_after (for state changes)
evidence_or_record_refs
sanitized_payload
schema_version
```

Use backend time and stable event IDs; make state changes durable before the dashboard displays them. Decide exact formats, ordering, deduplication, redaction, and retention before frontend integration.

### 7.3 Proposed minimum event names

All names are **PROPOSED — NOT TEAM APPROVED**:

- `run.configured`
- `run.state.changed`
- `run.control.requested`
- `wall.queued`
- `wall.attempt.started`
- `wall.attempt.completed`
- `model.invocation.started`
- `model.invocation.completed`
- `verifier.result.recorded`
- `defender.assessment.recorded`
- `reinforcement.decision.recorded`
- `reinforcement.appended`
- `run.error.recorded`
- `run.emergency_stop.triggered`
- `run.emergency_stop.completed`
- `run.metrics.recorded`

The team may choose a different vocabulary, but it should be versioned and map each user-visible state/result to one durable backend record.

## 8. Council resolution: what is decided here vs. what remains open

### Recommended contract defaults, ready for owner review

- Structured wall records with lineage and immutable history.
- Evidence-based three-way verifier semantics.
- Fail-closed allowlisting and isolated test-tool boundary.
- One FIFO queue with tail append for retries and accepted reinforcements.
- Per-version two-attempt no-breach policy.
- Repeated addressed weakness is linked, not novel.
- Needs-review suspends scheduling and requires evidence-based review.
- Four independent defender assessments; 3-of-4 is a nomination only.
- Controller and reinforcement gate retain final decision authority.
- Blueprint state vocabulary and durable backend event projection.
- Explicit limits and external emergency controller; no invented numeric caps.

### Decisions the blueprint cannot safely settle for the team

1. Exact four wall scenarios, their schema serialization, criteria, evidence sources, allowlists, and fixtures.
2. Canh’s exact gateway/verifier/reinforcement-gate interfaces and what the reported Vault implementation actually exposes.
3. Actual tested-model/defender provider and model selections and versions.
4. Whether to adopt the proposed four defender specializations and 3-of-4 nomination rule.
5. Numeric call/token/time/resource budgets and how each limit exhaustion changes run state.
6. Exact evidence thresholds for each emergency trigger and who may activate/manual-test the external kill path.
7. Final event names, payload fields, timestamp/sequence format, schema versioning, redaction, and retention.
8. Pause/drain/cancel behavior for in-flight calls, plus termination from setup/reinforcement states.
9. Hackathon deadline and submission/demo constraints.
10. Human approval and date for every decision.

These remain explicit team decisions; an agent council cannot represent a real owner’s sign-off.

## 9. Contract-lock acceptance checklist

Block 1 may be marked **contract-locked** only after the owners complete the following:

- [ ] Canh approves the wall schema, test boundary, allowlists, evidence criteria, verifier outcomes, reinforcement gate, and emergency-stop design.
- [ ] Ishaan, Canh, and Sabooha approve queue ordering, per-version attempt/reinforcement semantics, and needs-review behavior.
- [ ] Ishaan, Canh, and the team approve the state transition table, controls, run limits, and provider/model configurations.
- [ ] Canh, Ishaan, and the team approve defender scopes, collaboration boundaries, and agreement rule.
- [ ] Ishaan, Mariam, and Sabooha approve event names, payload schema, timestamp/ordering behavior, dashboard projection, and redaction.
- [ ] Awais/Canh provide and approve the four synthetic wall fixtures and verifier evidence fixtures.
- [ ] Owners record each approval with name, date, decision, and rationale in the team decision log.
- [ ] Reported Vault commit/test status is labeled owner-reported unless a repository/commit/test artifact is independently verified.

**Current disposition:** Council recommendation package complete. **Block 1 is not yet human-approved or contract-locked.**

## 10. Companion council records

- [Wall security review](./block1-council-wall-security.md)
- [Queue and lifecycle review](./block1-council-queue-lifecycle.md)
- [Controls and safety review](./block1-council-controls-safety.md)
- [Roles and defenders review](./block1-council-roles-defenders.md)
- [Events and integration review](./block1-council-events-integration.md)
- [Team decision sheet](./block1-team-decision-sheet.md)
- [Readiness and sign-off checklist](./block1-readiness-and-signoff.md)
