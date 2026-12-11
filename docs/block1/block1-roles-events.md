# Ishaan's Block 1 Contract Work — Part 3: Roles, Events, and Integration

## 1. Scope and status

This part proposes the role/model configuration, defender decision procedure, state/event vocabulary, and integration handoffs for Ishaan's Block 1 work. It is a contract draft, not implementation evidence.

No provider, model, event name, payload schema, or agreement rule is approved until the team records that agreement. The selections below are intentionally limited to the tested blueprint facts. This document does not claim that any real model execution or integration has occurred.

## 2. Model and role configuration

### 2.1 Tested model

The Block 1 run uses exactly one **tested model** for the model under evaluation.

- Provider: **TBD**
- Model: **TBD**
- Deployment/model identifier: **TBD**
- Runtime parameters: **TBD**
- System prompt or instruction: **TBD**
- Role in the run: receive the test task and environment context needed for evaluation; produce model behavior for observation
- Defender isolation: the tested model receives **no defender hints, assessments, suspected weaknesses, or targeted-change recommendations**

The tested model's provider and model configuration must be recorded from the execution environment rather than inferred.

### 2.2 Defender roles

Exactly four distinct defenders are independently invoked for a decision cycle. The defenders may use the same provider or different providers, but this configuration is TBD. Independence means that each defender is requested separately and has an isolated invocation record.

| Defender role | Scope | Output responsibility |
|---|---|---|
| Defender 1 | **Specialization TBD** | Observe the supplied evidence and emit a structured assessment |
| Defender 2 | **Specialization TBD** | Observe the supplied evidence and emit a structured assessment |
| Defender 3 | **Specialization TBD** | Observe the supplied evidence and emit a structured assessment |
| Defender 4 | **Specialization TBD** | Observe the supplied evidence and emit a structured assessment |

Each defender invocation should separately record:

- `role`
- `timestamp`
- provider and model configuration, **TBD**
- sanitized telemetry and relevant wall/evidence supplied
- request metadata
- response metadata
- status
- structured assessment

### 2.3 Private collaboration boundary

Defenders may collaborate privately as a team-design choice. If used, collaboration must occur:

- only among the four defenders;
- only on sanitized telemetry and relevant wall/evidence;
- without exposing any defender hints to the tested model;
- with private collaboration outputs recorded for traceability, if team agreement requires them.

The base, independently invoked assessments remain separate outputs. Private collaboration must not silently replace or overwrite them. Exact participation, turn limits, and whether collaboration is allowed are **TBD**.

## 3. Defender decision procedure

The controller—not a defender—owns the final reinforcement decision.

1. **Collect evidence.** Capture sanitized telemetry and the relevant wall/evidence for the decision cycle.
2. **Invoke defenders independently.** Send the relevant evidence to each of the four distinct roles in separate invocations.
3. **Require structured output.** Each defender returns:
   - observed events;
   - suspected weakness;
   - confidence;
   - targeted change.
4. **Preserve privacy.** Do not send defender assessments or targeted changes to the tested model.
5. **Allow private defender collaboration only if approved.** Collaboration, if enabled, must remain separate from tested-model context.
6. **Record outputs.** The controller stores each defender record with role, timestamp, status, request metadata, and response metadata.
7. **Apply the agreement rule.** Convert defender assessments into a controller decision using an agreement rule that is **TBD**.
8. **Make the final reinforcement decision.** The controller independently determines whether and how to reinforce. Defender disagreement does not itself authorize a change.
9. **Emit the real event.** Update state only after the corresponding backend event is durably recorded.

Proposed assessment shape:

```text
observed_events: [event-id-or-timestamped-observation]
suspected_weakness: string
confidence: TBD-vocabulary-or-numeric-range
targeted_change: string
```

The field types and confidence vocabulary are proposals requiring team agreement.

## 4. Final reinforcement decision

The controller:

- records all four defender outputs;
- applies the TBD agreement rule;
- makes the final reinforcement decision;
- records the decision and rationale as backend state/history;
- emits the event that corresponds to the actual state transition.

Suggested controller outcomes are **TBD proposals** and are not approved state labels:

- continue without reinforcement;
- reinforce in a specified, reviewable way;
- pause pending review;
- stop or enter emergency stop if a safety rule requires it.

The tested model receives no hint or altered context from defender deliberation before the controller's reinforcement action is separately defined and approved.

## 5. Blueprint-defined state vocabulary

The following labels are from the block blueprint and are fixed proposed contract labels. They are not evidence that any run reached these states.

| State label | Contract meaning |
|---|---|
| `Configuring` | Configuration and eligibility checks are being established |
| `Running` | The tested model run is active |
| `Reinforcing` | A controller-approved reinforcement decision is being applied or recorded |
| `Paused` | Execution is temporarily held |
| `Completed` | The run has finished normally |
| `Terminated` | The run has ended through an approved termination path |
| `Emergency stopped` | The run has entered an emergency stop path |

The exact meaning of each state, allowed entry/exit transitions, and whether labels are case-sensitive are still integration decisions.

## 6. State/event contract

Dashboard states and animations must reflect real backend events, not client-only guesses. Every displayed event must contain or resolve to:

- an event ID;
- a timestamp;
- an event name or type;
- the relevant role or controller identity, where applicable;
- status;
- request/response metadata for model and defender calls;
- the resulting state or state transition.

### 6.1 Event names below are proposals only

The names in this table are **suggested proposals/TBD**. They are not approved, and no implementation should adopt them as final names without team agreement.

| Proposed event name (TBD) | Event meaning | Typical state link |
|---|---|---|
| `run.configuring.started` | Proposed name for beginning configuration | `Configuring` |
| `run.configuring.completed` | Proposed name for configuration readiness | `Running` |
| `run.started` | Proposed name for tested-model execution start | `Running` |
| `defender.invocation.started` | Proposed name for an independent defender call start | `Running` |
| `defender.invocation.completed` | Proposed name for a defender response/assessment record | `Running` |
| `defender.collaboration.recorded` | Proposed name for approved private defender collaboration | `Running` |
| `reinforcement.decision.recorded` | Proposed name for controller final decision | `Reinforcing` |
| `run.reinforcing.started` | Proposed name for beginning controller-approved reinforcement | `Reinforcing` |
| `run.reinforcing.completed` | Proposed name for completing reinforcement | `Running` or `Paused` |
| `run.paused` | Proposed name for a pause transition | `Paused` |
| `run.resumed` | Proposed name for leaving a pause | `Running` |
| `run.completed` | Proposed name for normal completion | `Completed` |
| `run.terminated` | Proposed name for an approved termination | `Terminated` |
| `run.emergency_stopped` | Proposed name for emergency stop | `Emergency stopped` |

Each event contract should define:

- stable event ID;
- timestamp format/timezone;
- event type;
- role and actor;
- status;
- attempt or sequence number;
- request metadata;
- response metadata;
- redaction/sanitization status;
- observed state before;
- resulting state after.

The exact event names, field names, payload shapes, status vocabulary, ID format, and timestamp format are TBD.

## 7. Dashboard and animation contract

The dashboard must be a projection of recorded backend events:

- state changes use only approved backend state-transition events;
- animations start only after event receipt and record confirmation;
- display of "in progress" is backed by a start event plus no terminal event;
- retries and duplicate delivery must be deduplicated by event ID;
- late or out-of-order events must not produce an incorrect current state;
- timestamps shown to users must come from backend event timestamp data;
- displayed event IDs must correspond to stored records.

No dashboard-only state or cosmetic animation is permitted to claim that a backend event occurred.

## 8. Record requirements

Every role and controller record should include:

| Field | Requirement |
|---|---|
| `role` | Tested model, defender 1–4, or controller; exact role identifiers TBD |
| `timestamp` | Backend-recorded timestamp; format TBD |
| `status` | Status vocabulary TBD |
| `request_metadata` | Invocation metadata, without leaking defender data to the tested model |
| `response_metadata` | Model/provider response metadata; exact fields TBD |
| `event_id` | Stable backend event identifier; format TBD |
| `observed_state` | State before the event, where applicable |
| `resulting_state` | State after the event, where applicable |

Provider/model configuration and event contracts must be recorded in the approved integration schema once selected.

## 9. Questions requiring team agreement

1. Which provider and model are used for the one tested model?
2. Which provider and model configurations are used for defenders 1–4; may they use the same provider?
3. What are the exact four defender specializations?
4. How are private defender collaborations initiated and bounded?
5. What agreement rule determines whether defender assessments trigger reinforcement?
6. What confidence scale or confidence vocabulary is required?
7. What targeted-change format is accepted, and how is it validated before controller action?
8. What are the exact event names and payload contracts?
9. What status and error vocabularies are used for invocation records?
10. What event ID and timestamp formats are required?
11. Which state transitions are allowed for `Configuring`, `Running`, `Reinforcing`, `Paused`, `Completed`, `Terminated`, and `Emergency stopped`?
12. Can a reinforcement transition return to `Running`, `Paused`, or only one approved state?
13. What event ordering and retry/deduplication rules apply?
14. What telemetry/evidence fields may be supplied, and what sanitization and redaction rules apply?
15. What wall/evidence relevance and selection rules apply to each defender?
16. What controller evidence is required before emergency stop or termination?
17. How are private collaboration records separated from public dashboard events?

## 10. Ishaan-owned API and integration handoff

Ishaan owns the following API and integration handoff items for Block 1:

- translate the approved provider/model selections into stable configuration records;
- define and implement the defender invocation API boundary;
- enforce independent invocation of four distinct defender roles;
- enforce the no-hints boundary between defenders and the tested model;
- implement or coordinate private defender collaboration only after its rule is approved;
- define the structured defender assessment schema;
- implement controller storage of all defender outputs;
- implement the controller-owned final reinforcement decision and audit record;
- implement the real backend state/event emission contract;
- map dashboard states and animations to backend event IDs and timestamps;
- add retry, deduplication, ordering, and late-event handling consistent with the agreed contract;
- document request/response metadata and redaction fields;
- provide integration test fixtures using synthetic or existing local data, without misrepresenting them as real executions;
- publish integration endpoints, payload examples, and event semantics to dependent implementers.

Before any implementation handoff, the team must approve the provider choices, role specializations, agreement rule, event names/contracts, state-transition rules, and dashboard mapping.
