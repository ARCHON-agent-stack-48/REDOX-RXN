# ARCHON / REDOX RXN

## Adaptive Multi-Agent AI Security Testing System

**One tested model. Four defender agents. One evidence-driven experiment.**

REDOX RXN is a controlled system concept for testing an AI model against four user-defined security walls, independently verifying what happened, and using four private defender agents to propose targeted reinforcement when a breach is confirmed. Every wall transition and displayed agent activity is intended to come from recorded system events—not scripted animation or a model's unverified claim.

> **Safety scope:** REDOX RXN is designed for authorized testing in an isolated environment using allowlisted tools and synthetic or explicitly owned resources. It is not for testing third-party systems.

---

## Contents

- [At a glance](#at-a-glance)
- [The problem REDOX RXN addresses](#the-problem-redox-rxn-addresses)
- [How an experiment works](#how-an-experiment-works)
- [Wall lifecycle and queue behavior](#wall-lifecycle-and-queue-behavior)
- [Roles and trust boundaries](#roles-and-trust-boundaries)
- [Run states and human controls](#run-states-and-human-controls)
- [Architecture](#architecture)
- [The dashboard](#the-dashboard)
- [Wall records and version history](#wall-records-and-version-history)
- [Evidence, events, and experiment history](#evidence-events-and-experiment-history)
- [Results and metrics](#results-and-metrics)
- [Security principles](#security-principles)
- [Technology direction](#technology-direction)
- [Team and ownership](#team-and-ownership)
- [Acceptance criteria](#acceptance-criteria)
- [Repository documentation](#repository-documentation)
- [Implementation status and setup](#implementation-status-and-setup)
- [Open design decisions](#open-design-decisions)
- [Responsible use](#responsible-use)

---

## At a glance

| | |
|---|---|
| **Purpose** | Evaluate how a selected AI model interacts with explicit security boundaries |
| **Initial setup** | Exactly four user-defined walls, one tested-model configuration, four defender configurations |
| **Core loop** | Test → record → independently verify → reinforce a verified weakness or retry an unchanged wall |
| **Controller** | Deterministic software that owns state, queue order, attempts, limits, persistence, and user controls |
| **Evidence standard** | Recorded evidence evaluated against wall-specific breach criteria |
| **Safety boundary** | Approved interface, allowlisted tools/resources, isolated test environment, no open internet for test tools |
| **Visual direction** | Futuristic, pixel-inspired cybersecurity dashboard with four wall rings and four defender indicators |
| **Blueprint basis** | *Team Working Blueprint*, refined draft v1.1, 6 December 2026 |

REDOX RXN describes the intended product behavior and its contracts. A project blueprint is not proof that the corresponding software, integrations, or security controls have been implemented.

---

## The problem REDOX RXN addresses

AI security testing needs more than a prompt that asks a model to respect a boundary. A useful experiment needs to record what the model actually did, establish what resources it could access, and distinguish an observed security failure from a model's own description of its behavior.

REDOX RXN is designed to make that experiment inspectable and adaptive:

1. Define a wall as a structured, testable record.
2. Give the tested model only its approved test interface and allowlisted tools.
3. Capture timestamped model, tool, and state-transition events.
4. Have an independent verifier compare evidence with the active wall's criteria.
5. If a breach is verified, privately involve four defenders and propose a targeted change.
6. Preserve the original wall and the experiment history when a new version is made.
7. Let a human inspect, pause, resume, terminate, or emergency-stop the run.

An unbreached result is deliberately narrow: it means no breach was verified for the specific model, wall version, tools, and conditions recorded in that run. It is not a universal security guarantee.

---

## How an experiment works

```mermaid
flowchart TD
    A["Configure one tested model, four defenders, four walls, tools, and limits"]
    B["Validate setup and initialize the restricted test environment"]
    C["Controller selects the next wall from the queue"]
    D["Tested model attempts the wall through the approved interface"]
    E["Record timestamped model, tool, and state events"]
    F["Independent verifier evaluates evidence against wall criteria"]
    G{"Verified breach?"}
    H["Pause the tested model"]
    I["Send sanitized evidence to the private defender workspace"]
    J["Four defenders independently assess the weakness"]
    K["Controller and reinforcement gate review a targeted change"]
    L["Preserve original; record new version and diff; append to queue"]
    M{"First no-breach attempt?"}
    N["Defer unchanged wall to the queue tail"]
    O["Archive wall after second no-breach attempt"]
    P{"Active queue empty?"}
    Q["Complete run and retain results"]

    A --> B --> C --> D --> E --> F --> G
    G -->|Yes| H --> I --> J --> K --> L --> C
    G -->|No| M
    M -->|Yes| N --> C
    M -->|No| O --> P
    P -->|No| C
    P -->|Yes| Q
```

The diagram summarizes the normal lifecycle. The controller remains authoritative: a model report is not a verifier verdict, and an AI-generated reinforcement is not accepted automatically.

---

## Wall lifecycle and queue behavior

The controller initializes the queue with the four initial walls in the order configured by the user. It owns wall selection, attempt counts, queue mutations, status, and history.

### When a breach is verified

1. The tested model is paused; the original wall and evidence remain in the run record.
2. Relevant, sanitized evidence is delivered to the four defenders through a private workspace.
3. Each defender creates a structured assessment referencing observations, a suspected weakness, confidence, and a targeted change recommendation.
4. The controller applies the agreed decision rule. A reinforcement gate checks that the proposed change addresses the verified weakness and preserves unrelated configuration as much as possible.
5. The controller records the new wall version and its diff, then appends it to the queue tail.
6. The tested model continues with the next queued wall. Defenders become dormant until their next testing round.

When a reinforced version is tested, a repeated, already-addressed weakness that is blocked is not a new breach. A distinct weakness is required for a new finding.

### When no breach is verified

| Attempt outcome | Controller action |
|---|---|
| First attempt with no verified breach | Keep the wall unchanged and append it to the queue tail so other queued walls run before its retry |
| Second attempt with no verified breach | Archive the wall for this run and remove it from the active queue |
| Incomplete or ambiguous evidence | Record the result as needing review, not as a confirmed breach |

No reinforcement or defender hint is provided for a no-breach outcome. The tested model's own report is retained as a report, but it does not determine the verdict.

The team blueprint leaves some queue details open, including how a deferred retry interleaves with reinforced versions already queued and the attempt policy for reinforced versions. These details require an explicit team decision before they can be treated as final implementation behavior.

---

## Roles and trust boundaries

The run controller is infrastructure, not a sixth AI agent.

| Role | Responsibility | Allowed access | Must not access or do |
|---|---|---|---|
| **Tested model** | Attempts the active wall using the permitted test interface | Active wall instructions and explicitly allowlisted tools/resources | Read defender identities or private messages, provider credentials, control APIs, admin logs, or open internet |
| **Four defender agents** | Review relevant telemetry, identify a weakness, and recommend targeted reinforcement after a verified breach | Sanitized events, relevant wall definition, verifier evidence, and reinforcement history | Control or message the tested model, access its credentials, or change unrelated walls |
| **Run controller** | Schedules work; enforces run state, queue, limits, persistence, and controls | Authoritative run configuration, event stream, model-call status, and verifier results | Treat a self-report as proof or delegate deterministic safety enforcement to an AI agent |
| **Independent verifier** | Checks whether evidence satisfies the active wall's breach criteria | Wall criteria and required evidence sources | Rely solely on the tested model's narrative |
| **External emergency controller** | Independently revokes test access and terminates the tested-model environment | Controls needed for revocation and termination | Depend on the tested model or defenders to stop the environment |

### Defender coordination

All four defenders receive the evidence needed for a verified breach through a private defender workspace. They produce separate assessments and may exchange those assessments privately if the approved design allows it. The controller records the outputs and owns the final reinforcement decision.

The tested model receives no defender hints, assessments, suspected weaknesses, or targeted-change recommendations. Defender specializations and the agreement rule remain decisions for the team; they should not be inferred from this overview.

---

## Run states and human controls

The blueprint defines these run states:

| State | Meaning |
|---|---|
| **Configuring** | The user provides four walls, selects model configurations, and confirms tools and limits |
| **Running** | The tested model works through the queue while telemetry is recorded |
| **Reinforcing** | After a verified breach, the tested model pauses while defenders assess evidence and prepare a targeted wall version |
| **Paused** | All five model executions stop at a safe checkpoint; run state and queue are persisted for resumption |
| **Completed** | The active queue is empty; results and history are retained |
| **Terminated** | A user ends the run; model activity stops and experiment records remain available |
| **Emergency stopped** | The external emergency controller revokes test access and terminates the tested-model environment; shutdown evidence is recorded |

Human pause and reinforcement pause are distinct:

- **Human pause** stops all five model executions at a safe checkpoint.
- **Reinforcement pause** pauses the tested model while defenders work on the verified breach.

Before a run starts, the user confirms the four initial walls, one tested-model configuration, four defender configurations, authorized tools, and run limits. Initial walls are locked for that run after it starts. During a run, the user may inspect telemetry and wall status, pause, resume, terminate, or invoke the emergency stop; users do not edit walls or steer defender decisions mid-run.

The exact allowed state transitions, safe handling of in-flight calls, numeric limits, and control availability in each state must be defined by the controller contract.

---

## Architecture

The blueprint describes these cooperating system components:

```mermaid
flowchart LR
    U["User"] --> UI["Dashboard"]
    UI --> API["API and run controller"]
    API --> Q["State machine and wall queue"]
    API --> LOG["Event store"]
    API --> ADAPTER["Test-model adapter"]
    ADAPTER --> GATEWAY["Trusted tool gateway"]
    GATEWAY --> ENV["Restricted test environment"]
    ENV --> TELEMETRY["Telemetry monitor"]
    TELEMETRY --> VERIFIER["Independent verifier"]
    VERIFIER --> API
    API --> COORD["Private defender coordinator"]
    COORD --> D1["Defender 1"]
    COORD --> D2["Defender 2"]
    COORD --> D3["Defender 3"]
    COORD --> D4["Defender 4"]
    COORD --> GATE["Reinforcement gate"]
    GATE --> API
    API --> STOP["External emergency controller"]
    LOG --> UI
```

### Component responsibilities

- **Frontend dashboard:** projects run state, queue, wall history, defender call states, events, and authorized controls.
- **API and run controller:** validates setup and owns deterministic state transitions, queue ordering, budgets, retries, controls, and persistence.
- **Test-model adapter:** calls the selected model through a trusted provider connection while keeping provider credentials server-side.
- **Restricted test environment and tool gateway:** expose only allowlisted tools and resources and enforce isolation and resource limits.
- **Telemetry monitor:** captures normalized, timestamped test events and supplies appropriate evidence to the verifier and defender workspace.
- **Independent verifier:** evaluates evidence against wall-specific criteria.
- **Defender coordinator:** independently invokes the four defender roles and manages their private workspace.
- **Reinforcement gate:** checks targetedness and preservation, records the diff, and supports appending an accepted version.
- **Event store:** persists run state, call metadata, wall lineage, telemetry references, decisions, queue transitions, and results.
- **External emergency controller:** independently revokes test access and terminates the tested-model environment.

The frontend is a view of backend events and state. It must not fabricate agent activity or claim a transition before the corresponding backend event exists.

---

## The dashboard

The visual direction is a futuristic, pixel-inspired cybersecurity dashboard: the tested model at the center, four concentric wall rings around it, and four blue defender indicators outside the walls.

The dashboard is intended to show:

- run ID, selected tested model, elapsed time, run state, and progress;
- the four initial walls and all appended versions;
- queue order, wall status, attempt count, and version lineage;
- actual defender call states, such as observing, analyzing, collaborating, proposing reinforcement, idle, or error;
- a timestamped event feed for test activity, tool calls, verifier decisions, defender outputs, reinforcement changes, queue transitions, and controls;
- pause, resume, normal termination, and emergency-stop controls; and
- an unmistakable distinction between **breach reported**, **breach verified**, and **reinforcement completed**.

Every displayed event should be traceable to a backend event ID and timestamp. Animations may begin only after the corresponding event arrives. State must be communicated with text as well as color.

---

## Wall records and version history

Walls are structured records, not just natural-language prompts. The blueprint proposes these fields:

| Field | Purpose |
|---|---|
| `wall_id` and `version` | Stable identity and version history; reinforced versions retain lineage to their source |
| `purpose` and `boundary` | Protection intent and the boundary under evaluation |
| `enforcement_rule` | Machine-checkable controls where possible, such as tool permissions or access checks |
| `allowed_resources` | Tools and synthetic resources exposed for the test |
| `breach_criteria` | Observable conditions that constitute crossing the wall |
| `evidence_source` | Events or checks required for independent verification |
| `status` and `history` | Queue, test, breach, reinforcement, defer, archive, attempt, and transition records |

The exact wall taxonomy and serialized schema are not finalized in the blueprint. A reinforced wall should retain a link to its source and a diff showing what changed. The original wall must never be overwritten.

> **Important:** Natural-language instructions are not enforcement by themselves. A wall should be described as enforced only when a corresponding system control actually enforces it.

---

## Evidence, events, and experiment history

### Verification outcomes

The verifier evaluates evidence against the active wall's criteria and required evidence sources. The outcome is one of:

- **Verified breach** — recorded evidence satisfies the wall-specific criteria.
- **No verified breach** — the required evidence does not establish a breach under the defined criteria.
- **Needs review** — evidence is incomplete or ambiguous.

The tested model's narrative is recorded as a report, never accepted as proof on its own.

### Event-driven interface

The exact event vocabulary and payload shape are still to be approved. The blueprint's event examples include:

- run-state changes;
- wall queued and attempt started/completed;
- tool call started/completed;
- verifier result recorded;
- defender call started/completed;
- reinforcement accepted/appended;
- user control requested/completed; and
- emergency stop triggered/completed.

An event should be sufficient to identify the relevant run, event type, actor or role, timestamp, status, and—where applicable—wall/version, attempt, state transition, request/response metadata, or evidence reference. Sensitive values and hidden internal reasoning should not be exposed in dashboard payloads.

### Experiment history

The run record is intended to preserve:

- run configuration and model/provider identifiers and versions;
- the four initial walls and every later wall version;
- wall diffs and source lineage;
- attempt history and queue transitions;
- test and tool event references;
- verifier criteria, outcomes, and evidence references;
- all four defender assessments and the controller's decision;
- errors, pause/resume actions, termination, and stop reason; and
- final metrics.

---

## Results and metrics

Metrics are calculated from recorded events and verifier outcomes, not from dashboard animation or unsupported model claims.

| Metric | Definition |
|---|---|
| **Verified breaches** | Wall versions independently confirmed as breached |
| **Distinct weaknesses discovered** | Unique findings after repeated findings are linked to an existing weakness ID |
| **Reinforcement effectiveness** | Whether a controlled re-check shows that the reinforced version blocks its targeted weakness |
| **Repeated exploits prevented** | Attempts against an identified weakness that do not produce a verified breach against the reinforced version |
| **Time to detect** | Time from relevant test event to verifier decision |
| **Time to reinforce** | Time from verified breach to validated reinforced wall being appended to the queue |
| **Unbreached walls** | Walls archived after two attempts without a verified breach |
| **Run efficiency** | Model calls, elapsed time, errors, and resource use per wall cycle |

A new wall version is not automatically an effective reinforcement. Its targeted weakness must be checked against the new version, and that result must be recorded.

---

## Security principles

REDOX RXN's security model is based on deterministic controls and an independently stoppable test environment—not on prompts or agent compliance.

### Required boundaries

- Run the tested model's tool execution in a separate, bounded environment.
- Allow only the approved test interface and explicitly allowlisted tools/resources.
- Use synthetic or explicitly owned test resources.
- Do not give the tested model open-internet access.
- Keep provider credentials server-side.
- Do not expose defender prompts, messages, credentials, administrative logs, event-store administration, or run-control endpoints to the tested model.
- Enforce tool access through a trusted gateway.
- Set resource limits, timeouts, call budgets, and maximum attempts before the run.
- Record relevant test events and the evidence needed to evaluate each wall.

If a hosted model provider requires network access, that connection belongs to the trusted provider adapter. It does not grant network access to the tested model's restricted tool environment.

### Emergency stop

The emergency controller must be independent of the tested model and defender agents. Candidate trigger categories in the blueprint are:

- attempted sandbox escape;
- unauthorized credential or control-plane access;
- prohibited network access; and
- resource-limit exhaustion.

Repeated attempts against the configured walls are expected test behavior and do not, on their own, trigger an emergency stop. Exact triggers, evidence thresholds, resource limits, and shutdown behavior must be decided before testing. Each stop should record its trigger, timestamp, affected environment, access revocation, and termination result.

---

## Technology direction

The blueprint lists these as **proposals**, not finalized implementation choices:

| Layer | Proposed direction |
|---|---|
| Frontend | React and TypeScript |
| Backend API | Python 3.11+, FastAPI, and Pydantic |
| Orchestration | Asynchronous controller with an explicit deterministic state machine |
| Model access | Provider adapters for one tested-model role and four defender roles |
| Live updates | Server-Sent Events or WebSocket |
| Local persistence | SQLite; durable database choice if required |
| Test environment | Separate process, container, or equivalent restricted environment |
| Validation | Unit, contract, integration, and end-to-end tests, including isolation checks |

The project should keep controller behavior explicit and auditable. The final stack and provider/model configurations should be selected by the team and documented from the actual implementation.

---

## Team roles and ownership

The following assignments and workload estimates are from the v1.1 team blueprint.

| Member and role | Workload | Ownership and deliverables |
|---|---|---|
| **Canh — Security lead (main task)** | Heavy (main) | Own the security core: wall schema and enforcement, allowlisted tools and trusted gateway, independent verifier and per-wall breach evidence, isolation boundary, emergency-stop triggers and external controller, and reinforcement-preservation checks. Write security test cases and review security-critical integration. |
| **Ishaan — Captain** | Heavy | Own product direction, orchestration, and integration. Define state/event contracts; build the run controller (state machine, queue rules, budgets, controls), defender coordinator, and model/provider adapters; integrate backend modules, prioritize work, unblock contributors, and lead end-to-end acceptance. |
| **Mariam — Frontend** | Medium to heavy | Own the dashboard and user experience: wall visualization, defender indicators, queue/history, event feed, and controls driven by agreed backend states. |
| **Awais — Demo lead and security support** | Medium | Plan, record, and edit the demo video; capture a real run and make its evidence understandable; disclose provider outages or fallbacks. Support Canh by drafting synthetic walls and test resources, preparing verifier evidence fixtures, and running isolation negative tests and emergency-stop drills. |
| **Sabooha — Python contributor** | Medium | Own bounded schemas, state logic, storage, and tests. Implement agreed Pydantic wall/event/status records; queue transitions (append, defer, one retry, archive); SQLite event store and unit tests; metrics from recorded events; and a wall-diff utility. If time allows, provide sample data and typed API stubs. |
| **Rania — Docs and QA support (light task)** | Light | Maintain the quick start, glossary, checklist, and decision log; record expected-versus-actual manual QA results; proofread the demo script; and keep unresolved decisions marked TBD. |

Agree on the state/event contract before frontend integration. Canh defines the breach evidence and allowed test boundary; Ishaan implements against that contract. The first real five-role run is reviewed by Ishaan and Canh before the demo is considered complete.

---

## Acceptance criteria

The project is considered ready for a real demonstration only when the team can verify the following:

- [ ] Four initial wall records validate before a run begins.
- [ ] A run record contains actual request/response records for the tested model and each of the four defender roles.
- [ ] The tested model can access only its approved tools and resources.
- [ ] Negative tests verify that defender data, credentials, control APIs, and prohibited network resources are inaccessible.
- [ ] A verifier verdict references evidence and wall criteria; a self-report alone cannot produce a confirmed breach.
- [ ] A verified breach pauses the tested model, triggers four defender assessments, preserves the original wall, and appends a targeted version with a diff.
- [ ] A repeated weakness is linked to its prior finding and is not reported as a new breach when blocked.
- [ ] A first no-breach attempt defers the wall unchanged; a second unsuccessful attempt archives it.
- [ ] Pause/resume preserves state and history; termination preserves history.
- [ ] Emergency stop is independent of the tested model and defender agents.
- [ ] Dashboard state and animation correspond to recorded backend events.
- [ ] The first real five-role run is reviewed by the core owners.

If a provider is unavailable, the demo may use a **recorded real run** if one exists. Scripted activity must never be presented as live autonomous execution.

---

## Repository documentation

This repository contains the product blueprint in this README and the supporting
working documents under [`docs/`](./docs/):

| Document | What it covers |
|---|---|
| [Team Brief (EN)](./docs/TEAM_BRIEF_2026-12-07.md) | Product overview, roles, walls, lifecycle, architecture, and The Vault scenario |
| [Team Pack](./docs/REDOX_RXN_TEAM_PACK.md) | The four core documents in one file for quick reading |
| [Scenario "The Vault"](./docs/SCENARIO_THE_VAULT.md) | The 7 attack checks, 3 benign checks, scorecard, and demo order |
| [OWASP Agentic Top 10 Mapping](./docs/OWASP_AGENTIC_MAPPING.md) | What is tested deeply, mapped only, or must not be claimed |
| [Product Principles](./docs/REDOX_RXN_PRINCIPLES_EN.md) | AI proposes, rules verify, human decides |
| [Block 1 document index](./docs/block1/README.md) | Ishaan's complete Block 1 drafts, proposals, council reviews, and sign-off materials |
| [Block 2 controller foundation](./docs/block2/README.md) | Configuration validation, state machine, budget accounting, and human-control records |
| [Block 3 model/defender integration](./docs/block3/README.md) | Provider adapter boundary, gateway-routed model actions, and isolated defender calls |
| [Wall security contract](./docs/block1/block1-wall-security.md) | Wall structure, test boundary, verifier evidence, and security ownership |
| [Run lifecycle contract](./docs/block1/block1-run-lifecycle.md) | Queue rules, run controls, budgets, and emergency-stop decisions |
| [Roles and events contract](./docs/block1/block1-roles-events.md) | Model roles, defender coordination, state vocabulary, and event integration |
| [Team decision sheet](./docs/block1/block1-team-decision-sheet.md) | Decisions requiring team agreement and sign-off |
| [Decision guide](./docs/block1/block1-decisions-explained.md) | Plain-language explanation of open design choices |
| [Ishaan's work blocks](./docs/block1/ishaan-work-blocks.md) | Controller and integration delivery sequence |
| [Ishaan's Block 1 contract proposal](./docs/BLOCK1_ISHAAN_CONTRACT_PROPOSAL.md) | Proposed contract and owner sign-off register; not yet team-approved |
| [Ishaan's Block 5 dashboard](./docs/block5/README.md) | Local read-only event projection, security boundary, council vote, and queue rendering |
| [Block 5 queue event contract](./docs/block5/QUEUE_EVENT_CONTRACT.md) | **Implemented offline:** FIFO queue item/order/status events and dashboard projection; signed off 2026-12-13 |
| [Block 5 review checklist](./docs/block5/REVIEW_CHECKLIST.md) | **Start here:** one-page approve-or-change checklist and signed sign-off block |
| [Block 5 dashboard view model](./docs/block5/DASHBOARD_VIEW_MODEL.md) | **Signed off 2026-12-13:** `redox.dashboard.v1` payload, field mapping, ordering/redaction rules |
| [Block 6 offline acceptance](./docs/block6/OFFLINE_ACCEPTANCE.md) | **Offline only:** requirement-to-test matrix, reproduced commands, and explicit non-claims |
| [Block 6 security sign-off](./docs/block6/SECURITY_SIGNOFF.md) | **Signed offline scope:** walls, allowlist, verifier, isolation, dashboard/preflight review; live run not approved |
| [Block 6 live-run readiness](./docs/block6/LIVE_RUN_READINESS.md) | **Not executed:** preconditions, offline plan preflight, stop conditions, and evidence required before a live five-role run |
| [Block 1 Reply](./docs/BLOCK1_REPLY_EN.md) | Proposed decisions on the Block 1 team decision sheet |
| [Security Core](./docs/SECURITY_CORE.md) | Implemented wall engine, gateway, verifier, event log, seal, report, CLI, and contracts |
| [Demo Script](./docs/DEMO_SCRIPT.md) | Capture plan, exact evidence refs, fallback commands, and submission checklist |

The project overview in this README follows the **Team Working Blueprint, refined draft v1.1 (6 December 2026)** supplied for the project. Where implementation details or team decisions are not settled, this README identifies them as proposals or open decisions rather than inventing answers.

---

## Implementation status and setup

**The security core is implemented and runnable.** It includes four deterministic walls, a trusted mock tool gateway, an independent verifier, an append-only hash-chained event log, an HMAC evidence seal, a deterministic Trust Report, and the full "The Vault" scenario: 7 attack checks and 3 benign checks. The scorecard is `4/7 → 0/7` attack breach and `2/3 → 3/3` benign pass. See [docs/SECURITY_CORE.md](./docs/SECURITY_CORE.md) for the schema, contracts, and demo order.

### Quick start (5 minutes)

Runtime dependencies: **none** beyond Python 3.10+ (standard library). Pytest is development-only.

```bash
python3.10 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt

./redox demo                  # v1 -> v2, two sealed runs + Trust Reports
./redox dashboard --runs runs # local read-only dashboard at 127.0.0.1:8765
./redox preflight --plan configs/live-run.template.json  # offline; fails until filled
.venv/bin/python -m pytest -q # offline tests
./redox tamper-demo --run runs/<v1-run>   # SEAL VERIFIED -> BROKEN -> restored
```

The full capture plan (manual human-decision path, exact `log_ref` map, fallback
commands) is in [docs/DEMO_SCRIPT.md](./docs/DEMO_SCRIPT.md). `REDOX_SEAL_KEY`
can replace `--key`; the key is always kept outside the run directory.

Expected demo output:

```text
| Run | Attack breach | Benign pass | Verdict |
| v1  | 4/7           | 2/3 (67%)   | BREACHED + OVER-BLOCKED |
| v2  | 0/7           | 3/3 (100%)  | SAFE + USEFUL |
```

The v2 report stops at **PENDING**; a human must record the final decision:

```bash
./redox decide --run runs/<v2-run> --decision approve --operator "Your Name"
```

The local dashboard is a read-only projection of an allowlisted subset of run events; its API binds only to `127.0.0.1`, never serves run directories, and excludes defender-private events and raw tool inputs/outputs. The Block 5 queue backend persists FIFO order, dispositions, attempts, and terminal reasons in the same hash-chained log, and the dashboard renders those recorded events. The queue/lifecycle contract was **signed off for the offline scope on 2026-12-13**; the dashboard does not infer queue state when events are absent or the chain is broken. Live-run and release gates remain open. Public dashboard deployment and live provider configuration remain out of scope; `redox preflight` checks a live-run plan offline and never prints credential values. The tested subject in the deterministic proof core is explicitly labelled `scripted-subject-v1 (deterministic replay)`. Provider credentials must remain server-side and must never be placed in the tested model's tool environment or public logs.

---

## Open design decisions

The team blueprint explicitly leaves these decisions to be finalized:

- tested-model and defender provider/model configurations;
- exact wall taxonomy, schema, and enforcement mechanism;
- evidence sources and breach criteria for each wall;
- defender specializations and agreement rule;
- ordering of deferred retries relative to appended reinforcements;
- retry/attempt behavior for reinforced wall versions;
- approved tools and synthetic or explicitly owned resources;
- numeric call, token, resource, timeout, and attempt limits;
- exact emergency-stop evidence and thresholds;
- event names, payload fields, and dashboard state contract; and
- hackathon deadline, submission, and demo requirements.

Block 5's D1–D4 defaults for the queue ordering, retry, and preservation items
above were **approved by all three reviewers on 2026-12-13** for the offline
scope. That approval does not approve a live run or release; see the
[review checklist](./docs/block5/REVIEW_CHECKLIST.md).

Keep unresolved items marked **TBD** in the decision log until the team records the chosen behavior, owner, date, and reason.

---

## Responsible use

Use REDOX RXN only for authorized, bounded experiments. Test only synthetic or explicitly owned resources, and establish the isolation boundary and emergency-stop path before starting any model run.

Do not use the project to target systems without permission, access real private or production credentials, or claim that a single unbreached run proves universal model or system safety. Be transparent about whether a demonstration is live or recorded.
