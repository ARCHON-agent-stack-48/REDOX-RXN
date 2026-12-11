# Block 1 Council Recommendation: Events and Integration

**Status: PROPOSED — pending team sign-off.** This is a contract recommendation based on the accessible REDOX Block 1 drafts and blueprint. It does not report implementation or a live run. Every proposed serialization, field name, and event name below remains pending team sign-off.

## Recommendation

Treat the dashboard as a read-only projection of durable backend records. Give every backend event a stable ID and backend timestamp; every displayed event must link back to that stored record. Persist a versioned run record and linked evidence/decision records so a run can be reconstructed without relying on dashboard state or model-generated claims.

Keep the event envelope small and common across event kinds. Put kind-specific details in a typed payload or reference to a durable record. Prefer immutable references to large/private payloads over copying prompts, raw telemetry, or secrets into broadly consumed events.

## Proposed canonical event envelope

The following JSON is a discussion example, not an approved schema:

```json
{
  "event_id": "stable-backend-id",
  "event_type": "attempt.completed",
  "occurred_at": "backend UTC timestamp",
  "recorded_at": "durable-store UTC timestamp",
  "sequence": "run-local ordering value",
  "schema_version": "TBD",
  "run_id": "run reference",
  "actor": {
    "kind": "controller | model | verifier | defender | operator | external_controller",
    "id": "TBD"
  },
  "subject": {
    "wall_id": "TBD or null",
    "wall_version": "TBD or null",
    "attempt_id": "TBD or null",
    "invocation_id": "TBD or null"
  },
  "state": {
    "before": "TBD or null",
    "after": "TBD or null"
  },
  "status": "TBD",
  "correlation_id": "TBD",
  "causation_event_id": "TBD or null",
  "record_ref": "TBD or null",
  "payload": {},
  "redaction": "TBD"
}
```

### Envelope contract recommendations

- Generate `event_id` on the backend and use it as the deduplication key. It must identify one immutable event.
- Capture backend `occurred_at` and durable `recorded_at` in UTC. Do not substitute browser time. Exact timestamp encoding remains for approval.
- Provide deterministic per-run ordering, and define how consumers handle duplicate, late, or out-of-order delivery. Delivery order alone must not rewrite authoritative state.
- Include run and relevant wall/version/attempt/invocation references so events can be joined to their durable records.
- Include state-before/after only when the event records a real transition. Validate transitions against the controller's approved state machine.
- Keep secrets, credentials, hidden reasoning, and unrestricted raw provider payloads out of dashboard-facing events. Store only approved sanitized summaries or access-controlled references where retention is needed.
- Record metrics as backend facts with units, scope, and measurement time; do not make a dashboard estimate look like a recorded measurement.

## Minimal proposed event names

These are a compact starting vocabulary; names are not approved. Use one canonical spelling per event and document its payload before implementation.

| Proposed name | Records |
|---|---|
| `run.configured` | Immutable run configuration snapshot/reference and configuration version |
| `run.state.changed` | Controller-committed state transition; include stop/pause reason where applicable |
| `wall.queued` | A wall version entering the queue, with lineage and queue reference/position |
| `attempt.started` | Attempt identity, wall version, start timestamp, and relevant invocation context |
| `attempt.completed` | Attempt end/status, verifier outcome/evidence references, and disposition |
| `invocation.started` | One tested-model or defender invocation start and role/configuration references |
| `invocation.completed` | One invocation result/status, end timestamp, sanitized provider response metadata, or error reference |
| `defender.assessment.recorded` | One of the four independent structured assessments, linked to its invocation and evidence |
| `controller.decision.recorded` | Controller-owned disposition/reinforcement decision and concise, reviewable basis |
| `wall.version.created` | New wall version, parent lineage, and auditable diff reference |
| `run.error.recorded` | A run, verifier, adapter, persistence, or provider error with classification and affected record references |
| `run.metrics.recorded` | Measured metrics or counters, with name/unit/scope/time window |

Use the state event's `after` value to distinguish normal completion, termination, and emergency stop, and include a durable reason/reference. A dedicated stop event can be added if the team requires separate trigger and shutdown facts; do not imply shutdown succeeded merely because a stop was requested.

## Durable run record and traceability

The run record and linked records must preserve, at minimum:

- **Run configuration:** complete approved configuration snapshot/version, including actual provider, model, deployment/model identifiers and versions, runtime parameters, and configuration source. Capture values from the execution environment; never invent missing metadata.
- **Walls:** wall IDs, immutable versions, source/parent lineage, status/history, and the exact diff for each change or reinforcement.
- **Attempts and invocations:** attempt IDs and sequence, wall/version, role, start/end timestamps, status, invocation/provider request IDs when available, request/response metadata, retries, and failures/timeouts.
- **Verifier evidence:** verifier identity/version, outcome, criteria version, timestamp, evidence references/provenance, and concise finding. A model's self-report is not a verifier result.
- **Four defender assessments:** four separately traceable invocation and assessment records, with role, provider/model identifiers when available, status, timestamp, observed event/evidence references, suspected weakness, confidence representation, proposed targeted change, and limitations. Do not collapse the four records into a single vote.
- **Controller decisions:** decision maker, timestamp, outcome, linked evidence and assessments, wall/diff references, and concise operational rationale. The controller—not a defender—owns final state and reinforcement decisions.
- **Errors and stop reasons:** error class/code where available, affected operation, timing, recovery/disposition, and pause/termination/emergency-stop reason plus trigger/shutdown evidence where relevant.
- **Metrics:** measured values and units, scope (run/attempt/invocation/role), source, and measurement time/window.

All exact field names, payload types, retention/access rules, and provider-specific metadata remain pending sign-off. “Preserve” does not mean expose: hidden reasoning must not be captured or displayed. Keep only the structured assessments and concise operational rationale agreed by the team.

## Integration handoffs

| Owner | Handoff |
|---|---|
| **Ishaan — state/event contracts** | Own the canonical run/state/event contract; define transition authority, event creation and persistence boundary, ordering/deduplication behavior, and configuration/wall/attempt/decision references. Publish versioned examples and contract fixtures for consumers. Emit state changes only after the backend has committed the corresponding fact. |
| **Canh — breach evidence/test boundary** | Define the wall-specific breach criteria, verifier outcomes, evidence sources and references, evidence provenance, and test-boundary assertions. Provide the sanitized evidence contract consumed by attempts, the verifier, defenders, and controller. Distinguish a trigger/request from verified breach and from completed emergency shutdown. |
| **Mariam — dashboard** | Consume backend events or an approved backend read model; do not infer state from timers, animations, model text, or optimistic client actions. Show backend timestamps and event IDs, link each displayed event to its record, handle duplicates/late events without state regression, and render only the approved redacted projection. |
| **Sabooha — schemas/state/storage/tests** | Define durable schemas and relations for run configuration, event log, walls/versions/diffs, attempts, invocations, verifier evidence, four assessments, decisions, errors, stop reasons, and metrics. Ensure event and state writes are atomic or recoverably consistent; supply migration/validation rules and contract tests for persistence, replay, deduplication, and required fields. |

### Cross-owner integration sequence

1. Canh supplies the evidence and boundary contract; Ishaan defines the state/event semantics against it.
2. Sabooha's storage schema and test fixtures implement the signed contract; Ishaan publishes producer payload examples and event semantics.
3. Mariam binds the dashboard projection to those backend records and documents redaction and stale/out-of-order behavior.
4. Owners jointly verify end-to-end traceability from a displayed item to a stored event and its referenced records. Fixture/demo data must be labeled as such; it must not be presented as a live run.

## Contract-lock acceptance criteria

Lock the contract only when the accountable owners record approval and date for each applicable item, or explicitly mark it deferred with an owner and blocking impact:

- One canonical, versioned envelope is approved, including event ID, backend timestamp semantics, sequence/order, schema evolution, actor, references, status, and redaction.
- Event names, required payloads, status/error vocabulary, and event-to-record relationships are documented; no two names ambiguously represent the same fact.
- The controller's authoritative states, allowed transitions, pause/resume/terminate/stop semantics, and event/state consistency rules are signed off.
- Every record category listed above has a defined owner, durable storage/reference strategy, provenance, and approved access/redaction policy.
- Canh's verifier result and evidence-reference contract is explicit; insufficient or ambiguous evidence cannot be silently represented as a proven breach or no-breach.
- The four defender assessments remain independently identifiable and linked to their calls; controller decision authority is explicit.
- Dashboard mapping and delivery behavior are specified, including direct event-ID/timestamp traceability, deduplication, and out-of-order handling.
- Tests cover event schema validation, required-record presence, state transition rejection, event/reference traceability, persistence consistency, duplicate/late delivery, redaction, and fixture labeling.
- Unresolved decisions are visible in the sign-off record. No proposal is called approved by appearing in this document.

## What the blueprint/PDF alone cannot decide

The blueprint and available drafts establish product requirements and open questions, not all implementation choices. They cannot by themselves determine:

- provider, tested-model or defender model selections, deployment identifiers/versions, or runtime parameters;
- exact serialized payloads, field types, identifier formats, provider-specific metadata/error codes, token accounting, or timestamp encoding;
- numeric call/token/resource budgets, timeouts, retry limits, wall-attempt limits, and enforcement actions at each limit;
- delivery deadlines, submission/demo constraints, or which optional scope fits the schedule;
- team-approved event/state spellings, transition table, retention/access policy, and dashboard exposure beyond the stated safety/privacy requirements.

Those require runtime/provider facts and explicit owner/team decisions. The accessible REDOX documents are drafts and proposals, not evidence that a system executed. This recommendation makes no claim about live execution and does not verify any commit or reported test count.
