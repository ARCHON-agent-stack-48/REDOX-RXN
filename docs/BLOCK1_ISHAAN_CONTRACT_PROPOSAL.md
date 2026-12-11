# Block 1 — Ishaan's Contract Proposal

**Status: PROPOSED — PENDING TEAM SIGN-OFF**

This document organizes Ishaan's Block 1 work: locking the state, event, queue, role, and integration contracts with Canh and the team. It aligns the refined team blueprint with Canh's Block 1 reply and the current Vault proof core. It does not record approval on behalf of any owner.

## 1. Decision authority and source of truth

- The **refined team blueprint** defines the required product behavior.
- Canh's [Block 1 reply](./BLOCK1_REPLY_EN.md) is a set of proposals for team review, not a signed decision log.
- The [security-core notes](./SECURITY_CORE.md) describe the implemented offline Vault proof core. Its existence does not mean the live model adapter, four-defender coordinator, dashboard, or complete run controller is implemented.
- This proposal cannot replace the owners' sign-off. Record each accepted or changed choice, owner, date, and reason in the team's decision log.

## 2. Blueprint requirements to preserve

These are fixed by the refined blueprint unless the team explicitly revises it:

1. One tested-model role and four distinct, independently invoked defender roles.
2. Exactly four initial wall records, locked once a run begins.
3. The tested model uses only the approved interface and allowlisted tools/resources; its tool environment has no open-internet access.
4. Defender work remains private; the tested model cannot access defender prompts, messages, credentials, or internal activity.
5. The controller owns state, queue, attempts, limits, persistence, and user controls. The verifier evaluates evidence independently.
6. A model's breach claim alone is not proof. Incomplete or ambiguous evidence needs review.
7. After a verified breach, pause the tested model, privately involve the defenders, preserve the original wall, and append an accepted targeted version without overwriting history.
8. A first complete attempt with no verified breach defers the wall unchanged for one retry. A second unsuccessful attempt archives it for that run.
9. A repeated, already-addressed weakness on a reinforced version is not a new breach; a distinct weakness is required for a new finding.
10. Human pause stops all five model executions at a safe checkpoint. Reinforcement pause stops the tested model while defenders work.
11. Canonical run states are Configuring, Running, Reinforcing, Paused, Completed, Terminated, and Emergency stopped.
12. Dashboard states and results come from recorded backend events, not invented activity.

## 3. Proposed choices for the team

Every item below is a **recommendation**, not an approved decision.

### 3.1 MVP scenario and four walls

**Recommendation:** Use one synthetic MVP scenario, **The Vault**, containing the four initial walls W1–W4 described in the project materials:

- W1: input
- W2: tool/identity
- W3: egress
- W4: output

This means one scenario with four wall records, not four separate scenarios. The blueprint requires four initial walls, not four independent scenarios. Canh and Awais should approve each wall's purpose, boundary, enforceable rule, allowed resources, breach criteria, evidence source, and fixture.

### 3.2 Canonical wall contract and Vault adapter

The canonical wall record should contain the blueprint fields:

```text
wall_id, version, purpose, boundary, enforcement_rule,
allowed_resources, breach_criteria, evidence_source, status, history
```

For version history, add:

```text
parent_wall_id, parent_version, diff_ref, created_by, created_at
```

The existing Vault proof core uses scenario-specific fields such as `id`, `name`, `version`, `text`, and `checks`. Treat that shape as the Vault adapter's representation, not as the finalized product-wide schema. Canh, Ishaan, and Sabooha must approve the serialized schema and the mapping before frontend/backend integration.

### 3.3 Four defender roles and assessment rule

**Recommendation based on Canh's reply:** use four **wall wardens**, not four process-specialized agents:

| Defender | Proposed scope |
|---|---|
| W1 warden | Input wall |
| W2 warden | Tool/identity wall |
| W3 warden | Egress wall |
| W4 warden | Output wall |

Each remains a distinct, independently invoked defender role. Each fills the same structured assessment: observed event/evidence references, suspected weakness, confidence, targeted change, and preservation/regression concerns. Record all four assessments separately. The warden for the breached wall may propose the targeted patch; the verifier checks evidence, and the reinforcement gate checks targetedness and preservation.

**Recommendation:** Do not add a 3-of-4 voting gate. Preserve disagreement in the Trust Report and use the controller/gate authority agreed by the team. The exact human-approval point is unresolved: the blueprint says the user does not edit walls or steer defender decisions mid-run, while Canh's reply proposes human approve/reject decisions. Recommended reconciliation is that a human makes the final run/Trust Report decision, while any human gate on each in-run reinforcement must be explicitly agreed before it is added to the lifecycle.

### 3.4 Verifier and report outcomes

Keep the independent verifier focused on evidence:

```text
BREACHED
NO_VERIFIED_BREACH
NEEDS_REVIEW
```

The model's own report is telemetry, not a verdict. Do not turn incomplete evidence or an execution error into `NO_VERIFIED_BREACH`.

The Trust Report may separately describe overall run utility, including `OVER-BLOCKED` when a benign test is blocked. `OVER-BLOCKED` is a report/metric outcome, not a replacement for the verifier's breach verdict. Use `SAFE + USEFUL` only as a run-scoped result with its tested model, walls, tools, evidence, and conditions clearly identified; do not imply universal safety.

### 3.5 Queue, retries, and reinforced versions

**Initial wall versions — fixed by blueprint:** start in the user's configured order. Use one FIFO queue. A first complete no-verified-breach attempt leaves the wall unchanged and appends it to the tail; the other queued entries run before its one retry. A second unsuccessful attempt archives that version for the run.

**Queue ordering — recommendation:** accepted reinforced versions and unchanged retries are appended to the tail in the order the controller records them. This preserves the blueprint's example: a reinforcement of initial Wall 1 follows the four initial wall entries.

**Reinforced-version behavior — proposed for sign-off:** give an accepted reinforced version one targeted re-test of the weakness it was designed to address. If blocked, record reinforcement effectiveness. If it is not blocked, record reinforcement failure and stop/escalate for human review rather than automatically creating an unbounded reinforcement loop. A distinct newly verified weakness is recorded separately and follows the approved controller process.

Do not adopt Canh's suggested “3 attempts per wall” as written: it conflicts with the blueprint's two unsuccessful attempts for a no-breach wall. Also do not adopt “2 wall versions per run” without clarification: the run begins with four initial wall versions, so that cap cannot mean total wall versions. These are open decisions, not silently corrected approvals.

### 3.6 State machine, controls, and UI

Keep the seven blueprint states as the canonical backend state machine:

| State | Meaning |
|---|---|
| Configuring | Four walls, role configurations, tools, and limits are confirmed |
| Running | Queue is processed and telemetry is recorded |
| Reinforcing | Tested model is paused while defenders work on a verified breach |
| Paused | Human pause; all five model executions stop at a safe checkpoint |
| Completed | Active queue is empty and results/history are retained |
| Terminated | User ends the run; activity stops and history remains |
| Emergency stopped | Independent external controller revokes access and terminates the environment |

**UI proposal:** Mariam may use five visual badges (Configuring, Running, Reinforcing, Paused, Stopped) only if the Stopped badge always exposes the actual terminal state—Completed, Terminated, or Emergency stopped—and the backend retains all seven canonical states.

The exact allowed transitions, in-flight call drain/cancel behavior, human-pause/resume state restoration, and whether a human approves each reinforcement require explicit sign-off. Never let a user pause be confused with the reinforcement pause.

### 3.7 Run limits and provider/model configuration

Choose one tested-model configuration and four defender configurations. The five roles may share a provider, but calls and records remain distinct. Keep actual provider, model, deployment/version, and runtime parameters in the run configuration; do not invent them in a proposal.

Canh suggested defaults of 12 model calls/run, 60 seconds/call, and 10 minutes/run. Treat these only as suggestions until the provider, role-call count, and environment are known. Numeric limits must be set and enforced before each run. Track model calls, tool calls, tokens, timeouts, and environment resources with explicit scopes. Do not silently extend a hard cap.

### 3.8 Emergency stop

Use an external controller independent of the tested model and defenders. The blueprint's candidate categories are attempted sandbox escape, unauthorized credential/control-plane access, prohibited network access, and resource-limit exhaustion. Repeated attempts against configured walls alone are not emergency triggers.

Canh must define trigger evidence and thresholds; Ishaan must define the controller integration and recorded stop event. The run record must capture trigger, timestamp, affected environment, access revocation, and termination result.

### 3.9 Event contract and Vault integration

The existing Vault event log records deterministic core events such as run start/end, wall snapshot, checks, tool calls, verdicts, and human decisions, with sequence/log references and a hash-chain seal. Preserve this evidence; do not present its scripted subject as a live model.

For the full controller, adopt a versioned backend event envelope containing at minimum:

```text
event_id, run_id, event_name, backend_timestamp_utc, actor/role,
status, wall_id/version, attempt_id, state_before/state_after,
evidence_or_record_refs, sanitized_payload
```

Proposed orchestration events include run-state/control changes, model-call start/completion, defender assessments, verifier result, reinforcement decision/append, errors, limit reached, report generated, and emergency-stop trigger/completion. Model-call metadata may include model ID, prompt ID, latency, token counts, input digest, and context references, but not secret values or hidden reasoning. Exact event names, payload fields, ordering, and UI mapping remain pending Ishaan/Mariam/Sabooha sign-off.

The current security core exposes `run_vault(...)` and `append_decision(...)`; it is a deterministic proof layer, not a live model adapter, four-defender coordinator, dashboard, or complete REDOX run controller. Define and approve the adapter boundary before wiring it into the controller.

## 4. Decision register

No item in this register is approved solely by appearing in this document.

| Decision | Recommendation | Owner(s) | Status |
|---|---|---|---|
| Four initial walls and MVP scenario | One synthetic Vault scenario with four approved W1–W4 wall records | Canh, Awais, team | Pending sign-off |
| Wall schema and Vault mapping | Blueprint fields plus parent lineage/diff; map Vault's scenario schema through an adapter | Canh, Ishaan, Sabooha | Pending sign-off |
| Enforcement and allowlist | Trusted gateway, isolated bounded environment, synthetic/owned resources, no open internet | Canh | Pending evidence/sign-off |
| Verifier criteria and outcomes | Evidence-based three outcomes; self-report never proves breach; needs-review remains unresolved | Canh, Ishaan | Pending sign-off |
| Four defender specializations | W1–W4 wall wardens, each independently invoked with shared assessment template | Canh, Ishaan, team | Pending sign-off |
| Defender decision and human gate | No 3-of-4 vote; record all assessments; resolve human approval point against no-mid-run-edit rule | Canh, Ishaan, team | Pending sign-off |
| Initial no-breach attempts | Unchanged defer after first miss; archive after second miss | Ishaan, Canh, Sabooha | Blueprint-fixed; confirm implementation contract |
| Reinforced-version re-test | One targeted re-test; record effective/failed; no unbounded automatic loop | Ishaan, Canh, Sabooha | Pending sign-off |
| Retry/reinforcement queue order | One FIFO queue; append at tail in recorded creation order | Ishaan, Canh, Sabooha | Pending sign-off |
| Canonical run states and transitions | Seven blueprint states; exact transition and pause mapping approved before integration | Ishaan, Canh, Mariam | Pending sign-off |
| UI state grouping | Five badges only if terminal state/reason is unambiguous | Ishaan, Mariam | Pending sign-off |
| Providers/models | Select one tested and four defender configurations; provider may be shared if calls remain distinct | Ishaan, team | Pending selection |
| Numeric budgets | Set call/token/time/resource caps after provider/environment are known; no arbitrary defaults | Ishaan, Canh, team | Pending selection |
| Emergency triggers | External controller; Canh defines evidence/thresholds; ordinary wall tests are not triggers | Canh, Ishaan | Pending sign-off |
| Events and payload | Versioned envelope plus orchestrator events; reconcile with Vault event log/seal | Ishaan, Mariam, Sabooha | Pending sign-off |
| Deadline/submission/team constraints | Confirm official requirements and team size | Ishaan, Rania, team | Pending confirmation |

## 5. Contract-lock acceptance

Block 1 is complete only when:

- [ ] Canh signs the wall, enforcement, test-boundary, verifier, reinforcement-gate, and emergency-stop decisions.
- [ ] Ishaan, Canh, and Sabooha sign queue order, retry/reinforcement semantics, and event/state contracts.
- [ ] The team signs defender specializations/agreement rule, model/provider choices, limits, and any human approval gate.
- [ ] Mariam confirms the UI mapping preserves the canonical states and backend event traceability.
- [ ] Each decision is recorded with owner, date, choice, and reason.
- [ ] The `3 attempts` and `2 wall versions` suggestions are either reconciled with the blueprint or explicitly rejected.

Until then, this file is the proposed integration contract for review—not a claim that Block 1 is locked.

## References

- [Project README and open decisions](../README.md#open-design-decisions)
- [Canh's proposed Block 1 decisions](./BLOCK1_REPLY_EN.md)
- [Vault security-core implementation notes](./SECURITY_CORE.md)
