# Block 4 — Adaptive Reinforcement Lifecycle

**Status:** Implemented as an offline, event-gated lifecycle foundation.
The owner/team decisions marked pending below are not approved by this code
or by the agent council.

## Council vote record

Five agents independently reviewed the same four implementation questions.
All five voted **YES** on each:

| Decision | Vote | Implementation |
|---|---:|---|
| Only an event-backed independent verifier breach can start reinforcement. | 5–0 | `ReinforcementWorkflow.begin()` verifies the verifier actor, breach result, exact configured wall version, attempt, and referenced evidence. |
| An incomplete or invalid four-defender cycle cannot append or resume. | 5–0 | The lifecycle requires four recorded assessments and no failures; otherwise it remains `reinforcing`. |
| Defender `targeted_change` text is a proposal, not executable policy. | 5–0 | A structured `WallCandidate` is separately checked against a recorded gate decision and successful preservation-check event before append. |
| Keep orchestration separate from the deterministic proof runner. | 5–0 | The adaptive flow is in `src/redox/reinforcement.py`; `runner.py` remains unchanged. |

A follow-up ballot asked whether an explicit durable gate-acceptance event
must precede append, because the project documents mark the human approval
point and wall-mutation contract as pending owner sign-off. All five voted
**YES (5–0)**. An accepted defender cycle alone never mutates a wall.

## Flow and code

1. `ReinforcementWorkflow.begin()` accepts only a verifier-attributed,
   event-backed `breach` for a configured wall/version and matching attempt.
2. The controller enters `reinforcing`. `ModelInvocationService` holds the
   controller execution guard during each call: tested-model calls are
   allowed only in `running`; defender calls are allowed only in
   `reinforcing`. State transitions share the guard lock, so they cannot
   change run state until an in-flight call returns.
3. The coordinator sends only verifier-referenced, sanitized events to four
   sequential defender roles and records the cycle.
4. `append_accepted()` requires all four valid assessments, a structured
   next-version candidate, a recorded `reinforcement.gate.checked` acceptance,
   and a matching `wall_preservation_checked` event.
5. The accepted version and diff are appended to the hash-chained run log.
   The controller resumes only after that append is recorded.

The gate contract uses these event fields:

- `reinforcement.gate.checked`: `decision="accept"`, `cycle_id`,
  `breach_ref`, `candidate_digest`, all four `assessment_refs`,
  `evidence_digest`, `wall_id`, `source_version`, `candidate_version`,
  `targetedness_passed=True`, `preservation_passed=True`,
  `preservation_check_ref`, `approver`, and `approval_ref`.
- `wall_preservation_checked`: `passed=True`, `cycle_id`, the candidate
  digest, wall ID, source version, and candidate version.

`WallCandidate` records `wall_id`, next `version`, `parent_version`, `purpose`,
`boundary`, `enforcement_rule`, `allowed_resources`, `breach_criteria`,
`evidence_source`, `targeted_weakness`, and a `diff`. This is a validated
implementation schema, not the team's final wall-schema approval. Candidate
serialization is checked for non-finite/non-JSON values and known canary
secrets before it can enter the run log.

The workflow checks those records and candidate lineage, but it does not
cryptographically authenticate the gate actor/approver or independently prove
that a preservation check is semantically correct. The preservation checker
must be an independently reviewed, trusted component. Queue execution and
subsequent reinforced-wall retest were outside Block 4; Block 5 now supplies the
queue, and the Block 6 offline acceptance test covers append → retest → archive.

## Decisions still pending

- Canh/team sign-off on the final wall schema, enforcement semantics, and
  independent targetedness/preservation validator.
- Ishaan, Canh, and Sabooha sign-off on the exact in-run human approval point,
  queue semantics, reinforced-version attempt policy, and lifecycle event
  contract.
- Provider/model approval, credentials, private-log controls, and a genuine
  live five-role run remain separate prerequisites; this block's tests use
  offline fake adapters only.

The five-agent votes are engineering recommendations, not security review,
owner authorization, or team sign-off.

## Verification

```powershell
python -m pytest -q tests/test_reinforcement_lifecycle.py tests/test_model_roles.py tests/test_controller_foundation.py
```
