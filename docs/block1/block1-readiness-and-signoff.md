# Block 1 Readiness and Sign-off

## Purpose and status

This checklist assesses **contract-lock readiness** for Block 1. It is not an approval, implementation report, or completion certificate.

The contract materials remain working drafts for most Block 1 areas. The queue/lifecycle/dashboard contract was signed by Ishaan, Canh, and Sabooha on 2026-12-13 for the offline scope; other `TBD`/`pending approval` fields remain open. Therefore, **Block 1 as a whole is not approved or completed**.

Additional local implementation proposals for lifecycle and role/event contracts are also marked **PROPOSED — NOT TEAM APPROVED**. They are useful for implementation planning, but proposed transition tables, exact event catalogs, numeric limits, and a 3-of-4 defender rule do not convert any proposal into an approval.

## Reported status caveat

The following items were initially reported by Canh. The repository and branch have since been checked, but this checklist does not independently verify every implementation or runtime claim:

- commit `da5059f` was the visible repository baseline before the Block 1 documentation upload;
- a `scripted-subject-v1` state is reported;
- `v2` is reported as pending approval;
- Vault is reported offline;
- 35 offline tests are reported.

The earlier local-only inventory predates the repository checkout. The current checkout contains the Vault proof-core source and test modules. Its documentation lists 35 tests, but the suite was not run during this packaging task; do not present that pass count as independently verified here.

## Overall result

| Area | Current disposition |
|---|---|
| Draft contract coverage | Substantially prepared |
| Team decisions | **Open** |
| Local implementation evidence | **Vault proof core present; full five-role product not established** |
| Human sign-off | **Required** |
| Block 1 approval | **Not granted** |

## Acceptance checklist

Legend: **D** = documented locally; **R** = requested/required; **U** = unresolved; **H** = human/team decision; **L** = local evidence; **O** = owner report or user report.

| ID | Requirement | Owner | Known evidence | Status | Sign-off needed |
|---|---|---|---|---|---|
| W1 | One structured wall record, with stable ID/version, purpose/boundary, enforcement rule, allowed resources, breach criteria, evidence source, status/history, and lineage/diff support. | Canh, Ishaan, Sabooha | Blueprint §§3-4; `block1-wall-security.md`; `block1-team-decision-sheet.md` | D; schema/format U | H: exact schema and four wall taxonomy |
| W2 | Exactly four initial wall scenarios are available and use synthetic or explicitly owned resources, with no real third-party target or real credentials. | Canh, Awais | Blueprint §§1, 3-4 and §11; wall draft §6 | R/D; four scenarios U | H: fixture identities and criteria |
| W3 | Enforcement is machine-enforced where possible through a trusted gateway and isolated test environment; natural-language instructions are not treated as enforcement. | Canh | Blueprint §§2, 5-6; `block1-wall-security.md` §§2-3 | R; implementation U | H: mechanism and Canh security approval |
| W4 | The tested model has only the approved interface and allowlisted tools/resources, without open internet access. | Canh, with Awais | Blueprint §§2, 5-6; wall/security and decision drafts | R; allowlist U | H: exact allowlist and offline boundary |
| W5 | The tested model cannot access defender prompts/messages, credentials, control APIs, administrative logs, or event-store administration. | Canh, Ishaan | Blueprint §2 and §6; wall/security draft §3 | R; negative-test evidence U | H: implementation and negative-test sign-off |
| W6 | Independent verification requires wall criteria and evidence; model self-report alone is never proof. Three outcomes are breach proven, no breach proven, or review-needed. | Canh, Ishaan | Blueprint §§1, 4, 11; wall/security draft §5; `src/redox/verifier.py` | Proof-core verifier present; approved per-wall evidence U | H: criteria, evidence source, and verifier contract |
| W7 | Reinforcement preserves the original, addresses the verified weakness, records lineage/diff, and does not silently alter unrelated walls. | Canh, Ishaan | Blueprint §4; lifecycle and team-decision drafts | D proposal; gate U | H: preservation rule and implementation |
| L1 | Controller is authoritative for state, queue, attempts, verdicts, history, limits, and controls. | Ishaan | Blueprint §2 and §5; lifecycle draft §scope | D proposal | H: implementation/API contract |
| L2 | Initial queue contains the configured four walls in configured order. | Ishaan, Sabooha, Canh | Blueprint §4; lifecycle draft | D proposal | H: final queue transition contract |
| L3 | First no-breach result leaves the wall unchanged and appends it to the tail; it gets one later retry after other entries have an opportunity. | Ishaan, Sabooha, Canh | Blueprint §4; lifecycle draft | D proposal | H: confirm rule |
| L4 | Second no-breach result archives that wall version for the run and preserves attempt/evidence history. | Ishaan, Sabooha, Canh | Blueprint §4; lifecycle draft | D proposal | H: confirm rule |
| L5 | Verified breach pauses the tested model, invokes four defender assessments, preserves the original, and appends an accepted targeted reinforcement to the tail. | Ishaan, Canh, Sabooha | Blueprint §§4, 11; lifecycle and roles drafts | D proposal; ordering U | H: reinforcement semantics and approval |
| L6 | Retry/reinforcement cross-ordering is explicit: unchanged retries and reinforced entries must have a deterministic FIFO position. | Ishaan, Sabooha, Canh | Team decision sheet; lifecycle draft §4, §decision checklist | U | H: required decision |
| L7 | Reinforced-wall attempt limits and retry/archival behavior are explicit; each reinforced version has separate lineage and attempt history. | Ishaan, Canh, Sabooha | Blueprint §4; lifecycle and team-decision drafts | U | H: required decision |
| S1 | Canonical states are documented and transition rules are explicit for Configuring, Running, Reinforcing, Paused, Completed, Terminated, and Emergency stopped. | Ishaan, Canh | Blueprint §5; lifecycle/roles drafts | D proposal; transition map U | H: transition-table sign-off |
| S2 | Human pause stops all five executions at a safe checkpoint; reinforcement pause stops only the tested model. | Ishaan, Canh | Blueprint §§2,5; lifecycle draft §pause | D proposal; cancellation policy U | H: pause/resume and safe-stop mapping |
| S3 | Resume, normal terminate, and emergency stop have approved state mappings and terminal cleanup behavior. | Ishaan, Canh | Lifecycle draft §§pause-terminate-emergency; blueprint §5 | U | H: required decision |
| S4 | Per-run call, token, timeout, retry, wall-attempt, and resource limits have approved numeric values and enforcement scopes. | Ishaan, Canh, team | Blueprint §5 and §9; lifecycle draft §budgets | U | H: budgets and limits |
| S5 | Emergency stop is external and independent of AI roles, with exact evidence/thresholds for sandbox escape, unauthorized credentials/control-plane access, prohibited network access, and resource exhaustion. | Canh, Ishaan | Blueprint §§2,5-6; lifecycle draft | Candidate categories only | H: Canh emergency-stop design approval |
| S6 | Verified breaches do not themselves trigger emergency stop. | Canh, Ishaan | Blueprint §5; lifecycle draft | D proposal | H: confirm in stop design |
| R1 | Exactly one tested model and four distinct defender configurations are selected and recorded. | Ishaan, team | Blueprint §1; roles draft §2 | U | H: provider/model selections |
| R2 | Four defender specializations and structured assessment schema are approved. | Canh, Ishaan, team | Roles and team-decision drafts | U | H: required decision |
| R3 | The controller applies an approved defender agreement rule; disagreement or no quorum requires human review, not silent wall change. | Ishaan, Canh, team | Team-decision sheet; roles draft §3 | U; 3-of-4 is a proposal only | H: required decision |
| R4 | Defender collaboration, if allowed, is private, bounded, traceable, and never hints at the tested model. | Ishaan, Canh | Roles draft §§2-3 | U | H: approve or prohibit collaboration |
| R5 | Provider outage fallback uses a clearly labeled recorded real run only; scripted activity is never presented as live. | Ishaan, Awais, Rania | Blueprint §§9,11; roles and team-decision drafts | D policy | H: demo fallback approval |
| E1 | Stable event IDs, UTC/backend timestamps, event names, actor/role, status, wall/version/attempt, state before/after, and sanitized metadata are approved. | Ishaan, Mariam, Sabooha | Blueprint §7; roles draft §6; team decision sheet | U | H: canonical event schema |
| E2 | Canonical event names replace the proposed-only names and duplicate/late/out-of-order delivery is defined. | Ishaan, Mariam, Sabooha | Roles draft §6; team decision sheet | U | H: event contract |
| E3 | Dashboard state and animation are projections of durably recorded backend events, not client guesses or scripted status. | Mariam, Ishaan | Blueprint core promise and §7; roles draft §7 | D acceptance rule | H: Mariam/Ishaan integration sign-off |
| E4 | Run history preserves configuration, role/provider IDs, walls/diffs, attempts, evidence, assessments, decisions, errors, stop reason, and metrics. | Ishaan, Sabooha, Mariam | Blueprint §7 | D requirement | H: persistence/schema sign-off |
| H1 | Deadline and submission/demo requirements are confirmed to fit provider choice, budgets, and scope. | Ishaan, Rania, team | Team decision sheet | U | H: deadline/scope decision |
| H2 | The team decision log records final choice, owner, date, and reason for each Block 1 area; no unresolved item remains silently marked approved. | Ishaan, all owners | Team decision sheet sign-off table | U; all entries TBD | H: team sign-off |

### Repository evidence inventory

The following repository artifacts inform this checklist:

- [`README.md`](../../README.md) and [`SECURITY_CORE.md`](../SECURITY_CORE.md): product and proof-core scope.
- [`src/redox/`](../../src/redox/) and [`tests/`](../../tests/): implementation and test sources.
- [Block 1 document index](./README.md): all 16 working drafts, proposals, and reviews.

## Known blockers

1. **Security contract (offline scope):** Canh signed the wall/evidence,
   allowlist, isolation, seal, dashboard, and preflight contract in
   [`../block6/SECURITY_SIGNOFF.md`](../block6/SECURITY_SIGNOFF.md) on
   2026-12-13. Ishaan's live-integration acknowledgment, the target-host stop
   drill, and live-run evidence remain open.
2. **Lifecycle contract:** Retry-versus-reinforcement ordering, reinforced retry semantics, state transitions, pause/resume mappings, terminate behavior, timeout policy, and numeric budgets remain TBD.
3. **Role contract:** Tested-model and defender providers/models, defender specializations, agreement/quorum rule, collaboration rule, confidence schema, and exact event schema remain TBD.
4. **Four-wall fixtures:** The Vault supplies synthetic fixtures for W1–W4 and
   the 7 attack / 3 benign checks; Awais's formal approval of the live fixture
   set and any additional scenarios remains open.
5. **Evidence:** The proof-core implementation and tests are present. The full five-role run, full-product isolation evidence, and independently rerun test result are not established by this documentation package.
6. **Sign-off record:** The team decision sheet's approval fields are all TBD.
7. **Proposal status:** The reconciliation proposals contain suggested transition, FIFO, budget, and emergency values, but none is marked approved in local sources.
8. **Five-role run:** No local invocation record establishes a genuine tested-model call and four genuine defender calls.

## Handoff questions for Canh

The offline answers to questions 6–13 are consolidated in
[`../block6/SECURITY_SIGNOFF.md`](../block6/SECURITY_SIGNOFF.md). Questions that
concern live providers, credentials, numeric limits, and the target-host drill
remain open until the live-run gates are met.

1. What does `da5059f` establish about the Vault proof core, and which of its behaviors have owner-approved evidence?
2. What does `scripted-subject-v1` identify: a wall, fixture, test subject, or release tag? Which artifact proves it?
3. Which decisions are represented by `v2 pending approval`, and what evidence or diff is being reviewed?
4. What is the exact status and limitation of the Vault offline environment? Is it offline by configuration or outage? Is there a live operational log?
5. What is the content and output location of the reported 35 offline tests? Are they contract tests, unit tests, fixture checks, or negative security tests?
6. What is the exact wall schema and field format?
7. What are the four approved wall IDs/scenarios, enforcement rules, breach criteria, evidence sources, and allowed tools/resources?
8. What exact trusted-gateway and isolation controls enforce these boundaries?
9. What negative tests verify defender/credential/control/API/admin-log isolation and prohibited-network denial?
10. What independent verifier implementation and evidence threshold apply to each wall?
11. What exact emergency-stop triggers, thresholds, evidence requirements, and independent shutdown mechanism are approved?
12. Which reinforcement preserve/reject checks and repeated-weakness linkage rule are final?
13. What exact pause/resume, terminate, and emergency-stop mappings does the security design require from the controller?
14. Who records team approval, on which date, and with which rationale for each final contract decision?

## Can be marked complete now

These are documentation/workflow completions only, not Block 1 contract approval:

- Block 1 scope and ownership are summarized.
- The wall, lifecycle, role/event, and team-decision drafts exist locally.
- Fixed versus TBD requirements are identified in the drafts.
- The acceptance checklist is prepared.
- Open blockers and sign-off dependencies are enumerated.
- Handoff questions are prepared for Canh.
- A reconciled lifecycle and roles/events implementation plan is available as proposed, non-approved input.

## Requires human/team sign-off

None of the following may be marked complete from this review alone:

- Wall schema, taxonomy, and four fixtures.
- Test boundary, allowlists, enforcement, and negative isolation evidence.
- Breach and no-breach verdict criteria.
- Queue/retry/reinforcement semantics and state transitions.
- Pause, resume, terminate, and emergency-stop behavior.
- Provider/model choices and defender agreement rule.
- Budgets, limits, timeout, and retry values.
- Canonical event names, payloads, timestamps, status/error vocabulary, and dashboard mapping.
- Verified commit/branch status and test evidence.
- Any claim that Vault, `v1`, `v2`, or the 35 tests are approved.
- Final statement that Block 1 is approved or completed.

## Final readiness decision

**Status: Block 1 contract-lock is INCOMPLETE / PENDING TEAM SIGN-OFF.**

The drafts provide a usable proposed contract, but they are explicitly not approved decisions. The Vault proof core is present, but that does not establish a complete five-role run or team sign-off. Completion requires the named owners to record final decisions and provide verifiable evidence.
