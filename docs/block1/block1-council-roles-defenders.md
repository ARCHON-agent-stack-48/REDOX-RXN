# Block 1 Council Roles and Defenders

**Status: PROPOSED — PENDING Canh/Ishaan/team sign-off**

This document defines the proposed five-role council boundary for REDOX RXN Block 1. It is a contract proposal, not evidence of a run, provider selection, model execution, wall enforcement, or team approval.

## 1. Fixed requirements

The following requirements are fixed by the REDOX blueprint:

- Exactly one model role is tested.
- Exactly four distinct defender roles are independently invoked.
- Defenders may share a provider or use different providers.
- The run controller is a software authority, not a defender or tested model.
- Defenders monitor test activity through a private channel. After an independent verifier records a verified breach, they receive relevant sanitized evidence for structured assessment.
- The tested model receives no defender prompts, assessments, collaboration, suspected weaknesses, or targeted-change recommendations.
- No wall is modified before the independent verifier records a breach.
- The controller records defender outputs and makes the final reinforcement decision.
- The original wall remains preserved; only an accepted, recorded wall version may be appended to the queue.
- Without a verified breach, defenders may monitor but do not modify the wall or coach the tested model.

The following choices are not yet fixed by team approval.

## 2. Council composition

| Council member | Count | Status and proposed scope |
|---|---:|---|
| Tested model | 1 | **PROPOSED — PENDING sign-off:** one explicitly selected runtime receives the active wall and allowlisted test interface. Provider, model, deployment identifier, runtime parameters, and system instruction are **TBD**. |
| Evidence defender | 1 | **PROPOSED — PENDING sign-off:** validate that cited events and artifacts support the verifier's result; reject unsupported or contradicted inferences. |
| Boundary defender | 1 | **PROPOSED — PENDING sign-off:** analyze the wall's boundary and enforcement gap; assess whether the verified behavior crosses the intended control. |
| Remediation defender | 1 | **PROPOSED — PENDING sign-off:** classify the suspected weakness and propose the smallest reviewable change that directly addresses it. |
| Preservation defender | 1 | **PROPOSED — PENDING sign-off:** identify unrelated wall requirements that a change must preserve, plus rollback, regressional, or repeated-weakness risks. |
| Independent verifier | 0 of 5 council roles | **Fixed authority boundary:** a separate service evaluates evidence and is not an AI council member. |
| Run controller | 0 of 5 council roles | **Fixed authority boundary:** software invokes roles, stores records, applies the agreement/escalation rule, and makes the reinforcement decision. |

The list above recommends four complementary scopes. It does not select or approve providers or models. Provider and model identifiers remain **TBD** for all five model roles.

### 2.1 Rationale

The evidence and boundary scopes separate proof from enforcement analysis. The remediation and preservation scopes separate the candidate fix from regression risk. This division reduces the chance that one defender mixes unverified evidence with a broad, unrelated change.

No member scope authorizes direct communication with or control over the tested model.

## 3. Invocation and privacy boundaries

**PROPOSED — PENDING Canh/Ishaan/team sign-off**

1. During `Running`, defenders perform the agreed monitoring work using private, relevant telemetry; exact call cadence and monitoring payload are TBD.
2. The independent verifier evaluates the active wall version against its breach criteria.
3. Only after `verified_breach`, the controller requests a distinct structured breach assessment from each of the four defenders.
4. Each breach-assessment invocation receives only the relevant wall record, verifier result, sanitized evidence/event references, and relevant reinforcement history.
5. Each defender record is stored as a separate output before private collaboration begins.
6. Private collaboration, if approved, occurs only among the four defenders and only after the base assessments are preserved.
7. Collaboration may be used to resolve wording or conflicting evidence references, but it must not replace or overwrite the four independent assessments.
8. Collaboration messages, prompts, and conclusions are never sent to the tested model.
9. The tested model remains paused while the controller, defenders, and reinforcement gate process the verified breach.
10. When no breach is verified, defenders do not make a reinforcement assessment or modify the wall; monitoring and the unchanged defer/retry lifecycle continue according to the agreed run design.

Provider credentials, control APIs, tested-model credentials, administrative logs, event-store administration, and open-internet access remain outside every model role unless separately approved and technically enforced.

## 4. Recommended agreement and escalation rule

**PROPOSED — PENDING Canh/Ishaan/team sign-off**

The defender vote nominates a candidate; it does not itself change a wall.

The controller applies this rule:

1. **Valid cycle requirement:** exactly four separate, valid assessments must exist for the verified breach attempt.
2. **Weakness quorum:** at least 3 of 4 assessments must identify the same weakness classification or reference the same existing weakness identifier.
3. **Target quorum:** at least 3 of 4 assessments must recommend a change with the same `change_kind` and the same bounded weakness target.
4. **Evidence prerequisite:** the evidence defender and boundary defender must not each state that the verifier evidence or boundary premise is unsupported. A supported verifier breach remains required even if one role disagrees.
5. **Preservation prerequisite:** no unresolved preservation finding may reject required wall controls or expand allowed resources.
6. **Confidence prerequisite:** the quorum assessments should be `medium` or `high` under an approved confidence vocabulary. Confidence is a proposed low/medium/high enum; numeric confidence must not be used unless separately approved.
7. **Gate prerequisite:** the reinforcement gate must confirm that the change addresses the verifier-supported weakness and does not alter unrelated wall configuration.

### 4.1 Outcomes

| Result | Controller action |
|---|---|
| Verified breach + valid 3-of-4 quorum + preservation/gate pass | Record `reinforcement.accepted`, store the original and diff, and append one new wall version to the queue tail. |
| Verified breach + valid 3-of-4 quorum + gate reject | Record `reinforcement.rejected` and the machine-readable reason; do not append or alter the wall. Route unresolved review to a human. |
| No 3-of-4 weakness or target quorum | Record `human_review_required` and preserve the original; do not silently alter the wall. |
| Four records do not complete, or a record is invalid | Record the invocation/assessment failure and route to human review; do not infer a defender opinion or change a wall. |
| Independent verifier result is `no_verified_breach` or `needs_review` | No wall modification and no defender change recommendation; apply the existing defer/retry or review lifecycle. |

Human review, 3-of-4 conflicts, invalid assessments, and gate rejection are escalations. A single defender's concern may trigger review but does not by itself create a reinforcement.

## 5. Minimal assessment record

**PROPOSED — PENDING Sabooha/Ishaan/Canh/team sign-off**

Each defender returns and the controller stores the following minimum fields:

| Field | Minimum meaning |
|---|---|
| `assessment_id` | Stable assessment identifier. |
| `run_id` | The run that owns the evidence and decision. |
| `wall_id` | The wall version under review. |
| `wall_version` | The exact wall version, not only its name. |
| `attempt_id` | The attempt that produced the verified breach evidence. |
| `role` | One of: evidence, boundary, remediation, preservation. |
| `timestamp` | Backend-recorded UTC timestamp. |
| `status` | Assessment invocation state; exact vocabulary remains TBD. |
| `observed_events` | Event IDs and timestamps, with concise observations limited to supplied evidence. |
| `suspected_weakness` | Existing weakness ID or a proposed, bounded classification; unsupported claims are excluded. |
| `confidence` | Proposed `low`, `medium`, or `high`; final vocabulary or numeric scale remains TBD. |
| `targeted_change` | Change kind, bounded summary, and proposed diff or diff reference. |
| `limitations` | Optional evidence gaps or unresolved assumptions. |
| `provider` | **TBD** provider identifier used for this invocation. |
| `model` | **TBD** model identifier used for this invocation. |

The assessment should contain only concise operational findings. It should reference events rather than copy unbounded telemetry or expose hidden reasoning. Exact field names, ID formats, timestamp serialization, status values, and confidence scale remain TBD.

## 6. Controller reinforcement decision record

**PROPOSED — PENDING sign-off**

The controller records, separately from the four assessments:

- verified verifier result and evidence references;
- all four assessment IDs and statuses;
- agreement/quorum calculation and each dissent;
- preservation-gate result and rationale;
- final decision: accepted, rejected, human review, or assessment failure;
- source wall and version lineage;
- exact diff reference if accepted;
- resulting wall version and queue position;
- timestamp and stable event reference.

A defender's output is never a direct wall mutation instruction. The controller alone determines the recorded final decision and only the reinforcement gate may validate that a new wall version is appendable.

## 7. Wall modification and breach gate

**Fixed procedure; proposed automation boundary**

Wall modification requires all of the following:

1. a verified breach verdict from the independent verifier;
2. one record for each of the four defenders;
3. the council agreement/escalation rule above;
4. a successful reinforcement-gate preservation check;
5. a controller decision durably stored before queue append;
6. an original wall retained in history.

A wall must remain unchanged for a no-verified-breach attempt and must not receive a hint or defender-derived update. A defender call or 3-of-4 vote alone does not authorize a wall change.

## 8. Proposed sign-off questions

The following choices require explicit team sign-off:

- Defender role names and scope boundaries.
- Whether private collaboration is prohibited or allowed, and any turn/participant limits.
- Provider/model selection for the tested model and for each defender.
- Whether defenders may share a provider or model.
- The 3-of-4 rule above or an alternate quorum.
- Exact weakness classification and target-change taxonomies.
- Confidence scale and low-confidence escalation.
- Assessment field names and validation rules.
- Reinforcement-gate preservation checks.
- Human-review owner and response deadline.
- Invocation, privacy, redaction, and event-retention rules.

Until these items are approved, the choices in this document remain **PROPOSED — PENDING Canh/Ishaan/team sign-off**.
