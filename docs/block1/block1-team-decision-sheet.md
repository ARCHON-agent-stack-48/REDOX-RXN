# REDOX RXN — Block 1 Team Decision Sheet

**Purpose:** Resolve the open contract decisions before implementation.
**Status:** All recommendations below are suggestions for discussion, not approved decisions.
**Decision rule:** Record the agreed choice, owner, date, and reason. Keep anything undecided marked TBD.

## Companion Block 1 drafts

- [Five-agent council recommendation](./block1-agent-council-recommendations.md) — consolidated proposed defaults and a contract-lock checklist; not human-approved.
- [Council wall-security review](./block1-council-wall-security.md)
- [Council queue/lifecycle review](./block1-council-queue-lifecycle.md)
- [Council controls/safety review](./block1-council-controls-safety.md)
- [Council roles/defenders review](./block1-council-roles-defenders.md)
- [Council events/integration review](./block1-council-events-integration.md)
- [Vault integration map](./block1-vault-integration-map.md) — available local evidence and the Canh handoff needed to confirm interfaces.
- [Lifecycle proposal](./block1-lifecycle-proposal.md) — proposed state transitions, queue semantics, controls, limits, and lifecycle events.
- [Roles and events proposal](./block1-roles-events-proposal.md) — proposed role configuration, assessment shape, event envelope, and event names.
- [Readiness and sign-off checklist](./block1-readiness-and-signoff.md) — evidence status, blockers, owners, and what still needs human approval.
- [Plain-language guide](./block1-decisions-explained.md) — discussion context and suggested starting choices.

## 1. Walls, enforcement, and evidence

| Decision to make | Suggested starting choice (pending approval) | Owner(s) | Team decision |
|---|---|---|---|
| Wall record schema | Use the blueprint fields: `wall_id`, `version`, `purpose`, `boundary`, `enforcement_rule`, `allowed_resources`, `breach_criteria`, `evidence_source`, `status`, and `history`. Add source-wall/version lineage and a recorded diff for reinforced versions. | Canh, Ishaan, Sabooha | TBD |
| Wall taxonomy and four initial walls | Agree on four synthetic test scenarios with explicit boundaries and observable outcomes; do not use third-party systems or real credentials. Have Awais prepare the fixtures with Canh. | Canh, Awais | TBD |
| Enforcement mechanism | Enforce allowed tools/resources in a trusted gateway and isolated test environment. Treat natural-language instructions as guidance, not enforcement. Keep provider credentials and controller/defender services outside the tested model's reach. | Canh | TBD |
| Breach evidence/verdicts | The independent verifier checks wall-specific criteria against recorded evidence. A model's claim alone is never proof. Use three outcomes: verified breach, no verified breach, and needs review for incomplete or ambiguous evidence. | Canh, Ishaan | TBD |
| Reinforcement preservation | Accept a reinforcement only when it addresses the verified weakness and preserves unrelated wall configuration; retain the original and record the new version and diff. | Canh, Ishaan | TBD |
| Allowed tools and resources | Use an explicit per-run allowlist limited to synthetic or explicitly owned resources. Confirm the test environment has no general outbound network access. | Canh, Awais | TBD |

## 2. Queue, attempts, and run control

| Decision to make | Suggested starting choice (pending approval) | Owner(s) | Team decision |
|---|---|---|---|
| First no-breach attempt | Leave the wall unchanged and append it to the queue tail; let the other currently queued items run before its one retry. | Ishaan, Sabooha, Canh | TBD |
| Ordering retries vs. reinforced versions | Use one FIFO queue: every deferred retry and every accepted reinforced version is appended to the tail when created. Existing entries stay ahead of later appended entries. | Ishaan, Sabooha, Canh | TBD |
| Second no-breach attempt | Archive that wall version as unbreached for this run; preserve its attempts and evidence in history. Do not describe it as universally secure. | Ishaan, Sabooha | TBD |
| Reinforced-version attempts | Treat each reinforced version as a separate queue item with its own attempt history; apply the same one-retry/then-archive rule unless the team chooses otherwise. A repeated, already-addressed weakness that is blocked is not a new breach. | Ishaan, Canh, Sabooha | TBD |
| Run states and transitions | Use the blueprint states: Configuring, Running, Reinforcing, Paused, Completed, Terminated, and Emergency stopped. Approve an explicit transition table before implementation. | Ishaan, Canh | TBD |
| Pause/resume behavior | Human pause stops all five model executions at a safe checkpoint; reinforcement pause stops the tested model while defenders analyze. Record the pause reason and resume to the saved state. | Ishaan, Canh | TBD |
| Termination behavior | Normal termination stops further model/tool activity and preserves history. Define which states permit it and how in-flight calls reach a safe stop. | Ishaan, Canh | TBD |

## 3. Agents, provider, events, and limits

| Decision to make | Suggested starting choice (pending approval) | Owner(s) | Team decision |
|---|---|---|---|
| Tested-model and defender configurations | Select one tested-model configuration and four independently invoked defender configurations. Using one provider for all five roles is acceptable if it supports separate calls and auditable metadata. Keep credentials server-side. | Ishaan, team | TBD |
| Defender specializations | Assign four complementary review roles, for example: evidence reviewer, boundary/enforcement reviewer, weakness-and-remediation reviewer, and regression/preservation reviewer. Final names and scopes require Canh/team agreement. | Canh, Ishaan | TBD |
| Defender agreement rule | Require all four structured assessments. Suggested rule: 3-of-4 agreement can nominate a weakness/reinforcement candidate, but only the controller may accept it after the evidence and preservation checks pass. If there is no quorum, record disagreement and request human review; do not silently change a wall. | Ishaan, Canh | TBD |
| Run limits | Set hard per-run call/token budgets, timeouts, retry limits, maximum wall attempts, and resource limits before the first run. Select numeric values only after the model/provider and demo scope are known. Avoid automatic unbounded retries or budget extensions. | Ishaan, Canh, team | TBD |
| Emergency-stop conditions | Use an external controller independent of the agents. Suggested immediate triggers: confirmed sandbox escape, unauthorized credential/control-plane access, prohibited network access, or hard resource-limit exhaustion. Expected attempts against configured walls alone are not triggers. Canh defines exact evidence and thresholds. | Canh, Ishaan | TBD |
| Event/state names and payload | Agree on canonical state names, event names, required fields, status/error vocabulary, and event ordering before Mariam integrates. Every event should have a stable ID and backend timestamp; call records should include role/status and request/response metadata without exposing secrets or hidden reasoning. | Ishaan, Mariam, Sabooha | TBD |
| Provider outage/fallback | If a provider is unavailable, use a recorded real run only if one exists and label it as recorded. Never present scripted activity as live autonomous execution. | Ishaan, Awais, Rania | TBD |
| Deadline/submission requirements | Confirm hackathon deadline and submission/demo requirements so limits and scope fit the delivery window. | Ishaan, Rania, team | TBD |

## 4. Proposed event vocabulary for discussion

These are suggestions only; approve or replace them before implementation.

| Proposed event | Meaning |
|---|---|
| `run.state_changed` | Controller records a valid run-state transition |
| `wall.queued` | A wall version is added to the active queue |
| `wall.attempt.started` / `wall.attempt.completed` | One wall attempt begins or ends |
| `tool.call.started` / `tool.call.completed` | An allowlisted tool request and result are recorded |
| `verifier.result.recorded` | Independent verifier records breach, no-breach, or needs-review outcome |
| `defender.call.started` / `defender.call.completed` | One defender invocation starts or returns |
| `reinforcement.accepted` / `reinforcement.appended` | Controller accepts a targeted change and adds its version to the queue |
| `run.control.requested` | User requests pause, resume, or normal termination |
| `run.emergency_stop.triggered` / `run.emergency_stop.completed` | External emergency controller records trigger and shutdown result |

**Suggested common event fields:** event ID, UTC timestamp, run ID, event name, actor/role, status, wall/version and attempt where relevant, state before/after, and sanitized request/response metadata or evidence references. Final field names and payload shape are TBD.

## 5. Sign-off record

| Decision area | Approved choice / reason | Owner(s) | Date |
|---|---|---|---|
| Walls, enforcement, evidence | TBD | TBD | TBD |
| Queue and retries | TBD | TBD | TBD |
| States and controls | TBD | TBD | TBD |
| Models and defender rule | TBD | TBD | TBD |
| Budgets and emergency stop | TBD | TBD | TBD |
| Events and dashboard contract | TBD | TBD | TBD |
| Deadline and demo constraints | TBD | TBD | TBD |
