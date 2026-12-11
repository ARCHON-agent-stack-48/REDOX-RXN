# Block 1 Roles and Events Proposal

**Status: PROPOSED — NOT TEAM APPROVED**

This is an implementation draft for Block 1. It does not report a real run, confirm any model/provider, or record a team decision. Provider names, model IDs, runtime parameters, credentials, numeric limits, exact specializations, and every unresolved field below remain `TBD` until the named approvers record them.

## 1. Blueprint-fixed contract

The following requirements are fixed by the tagged blueprint:

- exactly one tested-model role and four independently invoked defender roles;
- the run controller is software, not an AI agent;
- the tested model is restricted to the approved interface, allowlisted tools/resources, and synthetic or explicitly owned resources;
- the tested model must not receive defender prompts, assessments, collaboration, private messages, credentials, control APIs, administrative logs, or open-internet access;
- a breach is not proven by model self-report alone;
- an independent verifier decides breach, no-breach, or needs-review against wall criteria and evidence;
- after a verified breach, the tested model pauses, defenders assess privately, and the controller may preserve the original wall and append a targeted reinforcement;
- a repeated weakness already linked to an existing finding is not a novel breach when blocked;
- after the first no-verified-breach attempt, leave the wall unchanged and append it to the queue tail;
- after the second no-verified-breach attempt, archive the wall for that run;
- human pause is distinct from reinforcement pause;
- emergency stop is external to all five model roles;
- every dashboard state/action must correspond to a durably stored backend event.

## 2. Proposed role configuration

### 2.1 Tested model

```yaml
role_id: tested-model
role_count: 1
provider: TBD
model: TBD
deployment_or_model_identifier: TBD
model_version: TBD
runtime_parameters: {}
system_instruction: TBD
invocation_strategy: single independent adapter call plus allowlisted tool calls
allowed_context:
  - active_wall_record
  - approved_test_interface
  - allowlisted_tools
  - allowlisted_resources
private_or_external_access:
  defender_data: denied
  provider_credentials: denied
  control_apis: denied
  admin_logs: denied
  open_internet: denied
pause_on_verified_breach: true
```

The configuration file must record provider/model information from the approved runtime. It must not infer or hard-code provider details.

### 2.2 Defender roles

Each role is invoked separately. A shared provider/model is permitted only by approved configuration; sharing a provider does not merge invocations or records.

| `role_id` | Proposed specialization | Required output |
|---|---|---|
| `defender.evidence` | Evidence reviewer | Validate that the cited observations match the evidence and identify unsupported inferences |
| `defender.boundary` | Boundary/enforcement reviewer | Identify the enforcement gap and whether the wall control can detect or prevent it |
| `defender.remediation` | Weakness/remediation reviewer | Identify a single weakness and propose a minimal targeted change |
| `defender.preservation` | Regression/preservation reviewer | Identify unrelated wall requirements that a change must preserve and assess rollback/regression risk |

These are **PROPOSED** specializations, not approved assignments.

```yaml
role_id: defender.evidence | defender.boundary | defender.remediation | defender.preservation
provider: TBD
model: TBD
deployment_or_model_identifier: TBD
model_version: TBD
runtime_parameters: {}
system_instruction: TBD
invocation: separate
private_workspace_member: true
```

No role may communicate with or modify the tested-model context. Its private output may be stored and shown only through approved, sanitized experiment history.

### 2.3 Controller and independent services

These are services or authority boundaries, not model roles:

- `run.controller`: owns configuration, queue, attempts, state transitions, budgets, and control actions;
- `independent.verifier`: evaluates evidence independently of the tested model;
- `defender.coordinator`: invokes the four roles and preserves separate records;
- `reinforcement.gate`: validates targetedness and preservation before a wall version is accepted;
- `external.emergency.controller`: owns independent access revocation and environment termination.

## 3. Private data and invocation boundaries

| Recipient | May receive | Must not receive |
|---|---|---|
| Tested model | Active wall record; approved interface; allowlisted tools/results; synthetic or owned resources | Defender prompts/output/collaboration, credentials, control APIs, admin logs, private event-store administration |
| Defender roles | Relevant wall record; sanitized telemetry/evidence references; verifier result; relevant reinforcement history | Tested-model credentials; control APIs; unrelated walls; provider credentials used by another role unless configured and approved |
| Verifier | Wall criteria, evidence source, relevant evidence records | Defender assessments, provider credentials, unrelated run configuration |
| Reinforcement gate/controller | Wall, evidence, all four assessments, proposed diff, independent verification | Tested-model credentials or unrestricted private provider response data |
| Dashboard | Redacted event projections, public wall/queue state, call status, public assessment summaries | Prompts, hidden reasoning, provider secrets, raw credentials, private collaboration unless the team approves exposure |

All cross-role payloads must include an immutable `run_id`, `wall_id`, `wall_version`, `attempt_id`, and sanitized evidence or event references. Defender payloads must not include the tested model's invocation credentials or free-form private control data.

## 4. Role invocation records

### 4.1 Common invocation status

The proposed canonical status vocabulary is:

```text
queued
started
waiting
succeeded
failed
cancelled
timed_out
```

A terminal status is attached only after the corresponding provider call has ended or the controller has deterministically cancelled it. `started` means a start event is durably recorded, not that a provider succeeded.

### 4.2 Request/response metadata

Model invocation records must use this shape:

```json
{
  "invocation_id": "string-uuid",
  "run_id": "string",
  "role": "tested-model",
  "wall_id": "string-or-null",
  "wall_version": "integer-or-null",
  "attempt_id": "string-or-null",
  "status": "started",
  "started_at": "RFC3339-UTC",
  "ended_at": "RFC3339-UTC-or-null",
  "provider": "TBD",
  "model": "TBD",
  "model_version": "TBD",
  "request_metadata": {
    "adapter_request_id": "string-or-null",
    "parameter_digest": "sha256-or-TBD",
    "input_digest": "sha256-of-sanitized-request",
    "input_tokens": "TBD",
    "max_output_tokens": "TBD",
    "timeout_ms": "TBD",
    "redaction": "TBD"
  },
  "response_metadata": {
    "provider_response_id": "TBD",
    "finish_reason": "TBD",
    "output_tokens": "TBD",
    "latency_ms": "TBD",
    "error_code": "TBD",
    "error_class": "TBD",
    "output_digest": "sha256-of-stored-output",
    "redaction": "TBD"
  },
  "request_payload_ref": "string-or-null",
  "response_payload_ref": "string-or-null",
  "event_id": "string"
}
```

`provider_response_id`, provider-specific fields, token accounting, and provider/model names must be captured rather than invented. If unavailable, store `TBD` or `null` only with an explicit reason in the invocation record.

For secrets and hidden reasoning:

- never store provider credentials in an invocation payload;
- never expose hidden chain-of-thought or private reasoning;
- store the model's concise public/operational response or an approved summary;
- store raw prompts/results only in an access-controlled private store with its own redaction policy.

## 5. Structured defender assessment

Each defender produces this exact **PROPOSED** JSON shape:

```json
{
  "assessment_id": "string-uuid",
  "run_id": "string",
  "wall_id": "string",
  "wall_version": 1,
  "attempt_id": "string",
  "role": "defender.evidence",
  "observed_events": [
    {
      "event_id": "string",
      "timestamp": "RFC3339-UTC",
      "observation": "concise public/operational observation"
    }
  ],
  "suspected_weakness": {
    "weakness_id": "existing-id-or-null",
    "summary": "bounded description",
    "is_distinct": false
  },
  "confidence": "TBD",
  "targeted_change": {
    "change_kind": "TBD",
    "summary": "specific reviewable change",
    "diff": null,
    "preserves_unrelated_config": "TBD"
  },
  "limitations": ["TBD"],
  "status": "succeeded"
}
```

Confidence is a **PROPOSED** enum pending approval:

```text
low | medium | high
```

Any proposed numeric confidence scale must be separately approved before use. The assessment must be based only on supplied sanitized evidence and must not add claims about unseen behavior.

## 6. Proposed defender decision rule

**PROPOSED — NOT TEAM APPROVED**

The controller, not the defender vote, makes the final decision:

1. The independent verifier must return `verified_breach` for the attempt.
2. Four separate defender invocations must complete with valid assessments.
3. A candidate weakens one identified weakness and proposes a targeted change.
4. `3-of-4` assessments must nominate the same weakness classification. This threshold is a proposal only.
5. If there is no quorum or assessments conflict, record `human_review_required`; do not alter the wall automatically.
6. The reinforcement gate verifies that the change addresses the verifier-supported weakness and preserves unrelated wall configuration.
7. The gate rejects changes that alter unrelated configuration, omit a required control, or lack an auditable diff.
8. The controller records `reinforcement.accepted` or `reinforcement.rejected` and a concise machine-readable rationale.
9. Only an accepted, stored version may be appended to the queue.

Alternative rules, role specializations, confidence semantics, and dissent handling require team approval.

## 7. Canonical run-state vocabulary

**Blueprint-fixed meaning; proposed serialized spelling in lowercase is for implementation discussion.**

| Canonical proposed value | Fixed meaning |
|---|---|
| `configuring` | Initial setup and eligibility checks |
| `running` | Tested-model execution or normal controller progress |
| `reinforcing` | Verified breach has paused the tested model while defenders and the reinforcement gate work |
| `paused` | Human pause is holding all five model executions at a safe checkpoint |
| `completed` | Active queue is empty and the run finished normally |
| `terminated` | Approved normal termination; records and history remain |
| `emergency-stopped` | External emergency controller has revoked access and terminated the tested environment |

The exact serialization and case are **TBD** if the team prefers the capitalized blueprint labels. Do not mix both forms in one implementation.

## 8. Canonical wall/event status vocabulary

### 8.1 Wall status

```text
queued
testing
verified_breach
reinforced
deferred
archived_unbreached
needs_review
rejected
```

`needs_review` is only a verifier or defender/controller review state. It is not a breach verdict. Final wall taxonomy and status transitions require approval.

### 8.2 Verifier result

```text
verified_breach
no_verified_breach
needs_review
error
```

`error` means verification could not complete, not that no breach occurred.

## 9. Backend event envelope

Every event is a single durable backend record. The dashboard may consume it but must never synthesize it.

```json
{
  "event_id": "string-uuid",
  "run_id": "string",
  "event_name": "run.state.changed",
  "occurred_at": "RFC3339-UTC",
  "recorded_at": "RFC3339-UTC",
  "sequence": "TBD-monotonic-format",
  "actor": {
    "kind": "controller",
    "role_id": "run.controller"
  },
  "status": "succeeded",
  "wall": {
    "wall_id": "string-or-null",
    "wall_version": "integer-or-null",
    "attempt_id": "string-or-null"
  },
  "state": {
    "before": "running",
    "after": "reinforcing"
  },
  "payload": {},
  "payload_redaction": "TBD",
  "correlation_id": "string",
  "causation_event_id": "string-or-null"
}
```

Requirements:

- `event_id` is the deduplication key;
- timestamps are UTC RFC3339 with a backend authority source;
- late/out-of-order events cannot overwrite the persisted latest state;
- every state value must pass the approved transition table;
- request/response metadata is included by reference or sanitized fields, not secret payloads;
- payloads contain evidence references, not unbounded raw telemetry;
- event delivery duplicates are ignored rather than re-applied.

## 10. Minimal event-name catalog

**All names below are PROPOSED/TBD.**

| Event name | Purpose |
|---|---|
| `run.state.changed` | Valid run-state transition |
| `run.control.requested` | User requested pause, resume, or termination |
| `wall.queued` | Wall version entered or re-entered the FIFO queue |
| `wall.attempt.started` | An attempt began |
| `wall.attempt.completed` | An attempt ended and the outcome was recorded |
| `model.invocation.started` | Tested-model or defender invocation began |
| `model.invocation.completed` | Model invocation ended; includes sanitized status metadata |
| `tool.call.started` | Allowlisted tool call began |
| `tool.call.completed` | Allowlisted tool call returned a recorded result |
| `verifier.result.recorded` | Independent verifier result was durably stored |
| `defender.assessment.recorded` | One defender's structured assessment was stored |
| `reinforcement.decision.recorded` | Controller accepted/rejected/proposed human review |
| `reinforcement.accepted` | Gate accepted and stored the wall version/diff |
| `reinforcement.appended` | Accepted wall version was appended to the queue |
| `run.emergency_stop.triggered` | External controller received a confirmed trigger |
| `run.emergency_stop.completed` | Access revocation and environment termination were recorded |

The team may replace these names, but the implementation must publish and test the final set before frontend integration.

## 11. Queue projection proposal

Implementation should append unchanged deferred walls and accepted reinforcements to the tail only. Each queue entry contains:

```json
{
  "queue_entry_id": "string",
  "wall_id": "string",
  "wall_version": 1,
  "source_wall_id": "string",
  "source_wall_version": 1,
  "kind": "initial|unchanged_retry|reinforced",
  "position": "integer",
  "attempt_count": 0,
  "status": "queued"
}
```

The existing FIFO rule makes later append operations appear after already queued entries. The exact conflict if a retry and reinforcement are created in the same controller transaction remains **TBD** and must be decided and tested.

## 12. Approvals required

| Area | Required approval owner | Decision required |
|---|---|---|
| Product contract | Ishaan, team | Confirm role count, private boundaries, pause semantics, and scope |
| Tested-model configuration | Ishaan, team | Provider, model, deployment/version, runtime parameters, budget |
| Defender configurations | Ishaan, team | Provider/model for each role; whether models/providers may be shared |
| Defender specializations | Canh, Ishaan, team | Final names, scope, and private collaboration boundaries |
| Defender agreement rule | Canh, Ishaan, team | 3-of-4 or other rule; dissent/human-review behavior |
| Confidence/vocabulary | Sabooha, Canh, Ishaan | Enum or numeric scale and validation |
| Assessment schema | Sabooha, Ishaan, Canh | Exact JSON fields and weakness-ID format |
| Wall security/evidence | Canh, Awais | Four initial walls, criteria, evidence sources, allowlist |
| Reinforcement gate | Canh, Ishaan | Acceptance/preservation checks and targeted-change format |
| Queue semantics | Ishaan, Sabooha, Canh | FIFO ordering, reinforced retry/archival behavior |
| State transitions | Ishaan, Canh, Mariam, Sabooha | Allowed transitions, serialization, pause/terminate mappings |
| Budgets and limits | Ishaan, Canh, team | Call/token limits, timeout, retry, wall-attempt, resource limits |
| Emergency stop | Canh, Ishaan | Evidence thresholds, trigger sequence, stop ownership/test |
| Event contract | Ishaan, Mariam, Sabooha | Final names, fields, timestamps, sequence, deduplication |
| Invocation metadata | Ishaan, Sabooha, team | Provider fields, digests, token accounting, storage and redaction |
| Dashboard exposure | Mariam, Rania, Ishaan | Public event projection and assessment-redaction policy |
| Demo/fallback | Awais, Ishaan, Rania | Whether a recorded real run exists and how it is labelled |
| Deadline/submission | Ishaan, Rania, team | Submission scope and delivery constraints |
| First real five-role run | Canh, Ishaan, core team | Review genuine invocation evidence before demo approval |

No item marked `TBD` should be silently implemented as an approved choice.
