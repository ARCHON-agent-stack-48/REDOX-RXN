# Block 1 — Canh Vault PoC Integration Map

## Scope and evidence status

This map separates **User-reported facts** from **Code/documentation-verified facts**. It was refreshed after checking out the REDOX-RXN repository. The checkout contains the deterministic Vault proof core and tests, but not the complete live five-role product.

The [security-core notes](../SECURITY_CORE.md) document the runnable proof core. The repository has implementation modules under `../../src/redox/` and test modules under `../../tests/`. The full live model adapter, four-defender coordinator, dashboard, and complete run controller remain outside that proof core.

## Commit/source availability

- **User-reported:** Canh reported `scripted-subject-v1`, a v2 state pending human approval, and 35 passing offline tests.
- **Code/documentation-verified:** the checked-out repository contains the Vault implementation, test files, and implementation notes. The notes describe 35 tests; this document-packaging task did not run them. The repository and branch must be verified from Git before relying on any particular commit status.
- **Scope limitation:** deterministic scripted replay is not a live model adapter or proof of the complete five-role system.

## Repository sources inspected

- [Project README](../../README.md)
- [Security-core implementation notes](../SECURITY_CORE.md)
- [Block 1 wall, lifecycle, roles, and decision drafts](./README.md)
- `../../src/redox/` and `../../tests/`

## Block 1 contract evidence and status

### Wall schema — blueprint fields, format/proposal not approved

The blueprint requires wall records to contain:

- `wall_id`
- `version`
- `purpose/boundary`
- `enforcement_rule`
- `allowed_resources`
- `breach_criteria`
- `evidence_source`
- `status/history`
- proposed/recommended source-wall lineage and a saved diff

The exact taxonomy, field format, version format, status values, history format, per-wall criteria, and evidence requirements remain TBD ([wall-security draft](./block1-wall-security.md)). The supplied Team Working Blueprint is the source for fixed requirements; it is not duplicated in this document package.

### Model, role, and function/CLI boundaries

The proof core exposes runnable CLI commands and source modules. It is not the complete controller/API or live adapter; see [`SECURITY_CORE.md`](../SECURITY_CORE.md) for its scope.

The contract defines authority boundaries, not executable interfaces:

- one tested-model role;
- four separately invoked defender roles;
- a run controller as the authoritative software component;
- an independent verifier;
- a reinforcement gate;
- an external emergency controller.

These boundaries are defined in the supplied Team Working Blueprint and elaborated in the [roles and events proposal](./block1-roles-events-proposal.md).

Ishaan's Block 1 handoff is to define stable configuration records, the defender invocation boundary, four independent invocations, controller-owned reinforcement decisions, and backend event emission; no concrete function or CLI names are supplied (`./block1-roles-events.md:224-241`).

### Proposed model-invocation shape — not approved

A proposed invocation record contains `invocation_id`, `run_id`, `role`, `wall_id`, `wall_version`, `attempt_id`, `status`, `started_at`, `ended_at`, provider/model/model-version fields, request/response metadata, payload references, and `event_id` (`./block1-roles-events-proposal.md:127-162`). Provider-specific fields and token accounting must come from the runtime; this proposal explicitly forbids invented provider names or stored credentials (`./block1-roles-events-proposal.md:164-170`).

The proposed invocation statuses are `queued`, `started`, `waiting`, `succeeded`, `failed`, `cancelled`, and `timed_out` (`./block1-roles-events-proposal.md:106-120`).

### Verifier outcomes

The fixed/documented verifier outcomes are:

- `verified_breach` / `breach proven`
- `no_verified_breach` / `no breach proven by required evidence`
- `needs_review` for incomplete or ambiguous evidence

Model self-report alone is never proof ([wall-security draft](./block1-wall-security.md)). The proof core includes an independent verifier at `../../src/redox/verifier.py`; team-approved per-wall criteria and evidence requirements remain open ([readiness checklist](./block1-readiness-and-signoff.md)).

### Event/log format — proposed only

The blueprint-level requirement is a durable event sufficient to identify event ID, timestamp, event type, actor/role, status, relevant wall/version/attempt, state transition, request/response metadata, and evidence reference, while excluding secrets and hidden reasoning. See the supplied Team Working Blueprint and [roles and events draft](./block1-roles-events.md).

The implementation proposal gives an event envelope with `event_id`, `run_id`, `event_name`, `occurred_at`, `recorded_at`, `sequence`, `actor`, `status`, `wall`, `state`, `payload`, `payload_redaction`, `correlation_id`, and `causation_event_id`; timestamps are RFC3339 UTC and `event_id` is the deduplication key (`./block1-roles-events-proposal.md:285-321`).

The proposed event names include `run.state.changed`, `wall.queued`, `wall.attempt.started/completed`, `tool.call.started/completed`, `verifier.result.recorded`, `defender.assessment.recorded`, `reinforcement.accepted/appended`, and emergency-stop events. All names and payload fields remain TBD/proposed (`./block1-roles-events-proposal.md:323-346`; `./block1-team-decision-sheet.md:43-51`).

### Reinforcement status and approval

**Not approved or implemented.** The README and security contract require preservation of the original wall, a targeted change, lineage/diff support, and evidence that the weakness is addressed without altering unrelated configuration (`../../README.md:249-259`; `./block1-wall-security.md:111-116`).

The proposed defender assessment shape includes `assessment_id`, run/wall/attempt identifiers, role, `observed_events`, `suspected_weakness`, `confidence`, `targeted_change`, `limitations`, and status (`./block1-roles-events-proposal.md:179-207`). The proposed 3-of-4 nomination rule and 3-of-4 quorum are explicitly not team approved (`./block1-roles-events-proposal.md:218-234`). The current team decision sheet records reinforcement preservation and agreement details as TBD (`./block1-team-decision-sheet.md:14-15`; `:35-36`).

Only a preservation-checked, accepted, stored version may be appended; conflicting or incomplete assessments require human review rather than silent wall change (`./block1-roles-events-proposal.md:218-232`; `./block1-lifecycle-proposal.md:62-68`).

## Lifecycle/queue requirements

The fixed/documented lifecycle requirements include:

1. initial queue of the four configured wall versions;
2. first no-verified-breach attempt leaves the wall unchanged and appends it to the tail;
3. the retry occurs after existing queue entries have opportunity;
4. second no-verified-breach attempt archives that wall version;
5. verified breach pauses the tested model, runs four defenders, preserves the original, and appends one accepted reinforced version;
6. ordinary verified breach results do not trigger emergency stop.

The contract evidence is the [run lifecycle draft](./block1-run-lifecycle.md) and supplied Team Working Blueprint. Reinforced-version retry/archival behavior and retry-versus-reinforcement interleaving remain TBD ([readiness checklist](./block1-readiness-and-signoff.md)).

## Test status

The repository includes test sources under `../../tests/`, and [security-core notes](../SECURITY_CORE.md) document 35 tests. This packaging task did not run the suite, so it does not independently confirm the reported pass result.

The checked-out tests exercise the proof core. This document-packaging task did not run them, and they do not establish the full-product acceptance requirements:

- unit, contract, integration, and end-to-end test categories are proposed in the supplied Team Working Blueprint;
- blueprint acceptance checks require four valid walls, one genuine tested-model call and four genuine defender calls, allowlist/negative boundary checks, independent verifier evidence, reinforcement lineage/diff, retry/archive behavior, controls, emergency stop, and backend-driven dashboard states;
- the readiness checklist records the remaining full-product isolation evidence, five-role run, and human sign-offs as outstanding ([readiness checklist](./block1-readiness-and-signoff.md)).

The README's acceptance section additionally requires negative tests for defender data, credentials, control APIs, prohibited network, and a verifier verdict tied to evidence (`../../README.md:395-402`).

## What Canh must provide

Canh must provide verifiable artifacts for each of the following:

1. explain the relationship between the reported `da5059f` baseline and the current branch state, and provide any owner-held deployment or runtime evidence.
2. meaning and source artifact for `scripted-subject-v1` and the reviewed `v2` state.
3. Vault offline status, operational/log evidence, and whether offline means configuration or an outage.
4. the reported 35-test content, output location, runner, pass/fail log, and whether tests are unit, contract, fixture, isolation, verifier, or emergency-stop tests.
5. exact wall schema/serialization and four approved wall IDs/scenarios.
6. exact per-wall breach criteria, evidence sources, allowlists, synthetic fixtures, and fixture provenance.
7. trusted-gateway and isolated-test implementation evidence.
8. independent-verifier implementation and negative isolation test evidence.
9. exact reinforcement gate/preservation checks and repeated-weakness linkage.
10. approved emergency-stop triggers, thresholds, evidence, and external shutdown implementation.
11. final event names/payload/status format and pause/resume/terminate mappings.
12. provider/model/runtime details only if Canh owns or supplies them; no provider details may be invented.
