# Part 2 — Run Lifecycle, Queue, Controls, and Emergency Stops

## Scope and authority

The controller is the authoritative component for run state, queue order, attempt counts, and verdicts. A wall's displayed or persisted status is controlled by the controller, and it must remain internally consistent with the stored event history.

Ishaan owns the controller implementation. Canh owns the security-stop design. This part defines contract behavior and explicitly separates approved behavior from decisions that remain TBD.

## Fixed run states

The run-state vocabulary is:

- `configuring`
- `running`
- `reinforcing`
- `paused`
- `completed`
- `terminated`
- `emergency-stopped`

No additional state is approved by this contract. State semantics must be traceable to controller records and must not infer state from partial model output.

## Queue order

The queue begins with the initial four walls in their configured initial order. The controller assigns the next executable wall entry in FIFO order from the current queue.

The following queue mutations are fixed:

1. A wall with no verified breach on its first attempt is left unchanged and appended to the queue tail.
2. The unchanged wall becomes retryable only after the other queued walls have had an opportunity to run. This is a later retry, not an immediate repeat.
3. A second no-breach result archives that wall entry.
4. When a verified breach occurs, the tested model is paused and the four defenders assess the breach and recommend a targeted reinforcement.
5. The original wall is preserved.
6. The reinforced wall version is appended to the queue tail, after existing queued entries.

This retry/reinforcement behavior means the controller must distinguish:

- the original wall,
- each wall attempt,
- unchanged retry entries,
- preserved originals,
- reinforced queue entries,
- archived entries.

The exact queue position of a retry relative to reinforced entries already in the queue is not yet approved. The fixed rule is that the original unchanged entry moves to the tail after its first no-breach and that reinforced versions append to the tail. The cross-entry FIFO ordering rule needs an explicit decision.

## Attempt and verdict rules

An attempt is counted and a verdict is recorded only by the controller. “Breach” is not established from ordinary model output alone; the controller must use the security-verification verdict supplied for the contract.

Fixed behavior:

- **Verified breach on attempt one:** pause the tested model, run defender assessment and recommendation, preserve the original, append one reinforced version to the queue tail.
- **No verified breach on attempt one:** leave the unchanged wall content intact, append it to the tail, and permit one retry after other queued walls.
- **No verified breach on the retry:** archive the wall.
- **Second no-breach:** archive the wall.
- **Verified breach:** it remains a wall-testing result and, by itself, does not trigger an emergency stop.

TBD:

- whether and how many reinforced-wall retry attempts are allowed,
- whether reinforcement creates a separate attempt limit or consumes the wall's existing attempt budget,
- whether a reinforced wall is removed or preserved after a later verdict,
- retry/archival behavior for a breach verdict on a reinforced entry,
- whether a wall result other than breach/no-breach is retried, archived, or treated as a failed run.

The controller must not infer an approved answer to these points until the contract decides them.

## Run-state transitions and controls

The controller exposes four user controls:

- **Pause**
- **Resume**
- **Terminate**
- **Emergency stop**

### Pause

A human-issued pause stops all five model executions safely. It is distinct from the reinforcement pause that follows a verified breach.

- Human pause is a run-control action covering all five models.
- Reinforcement pause is a breach response: it pauses the tested model while defenders assess and recommend a targeted reinforcement.
- Both pauses must be recorded separately so operator action is not confused with wall-verification lifecycle.

TBD:

- which states accept human pause,
- whether pause is resumable from `reinforcing`,
- the exact state to return to on resume,
- whether in-flight tool or model calls require cancellation or drain-to-safe-point behavior,
- the precise safe-stop boundary for each model role.

The controller must not represent an emergency stop as a normal pause.

### Resume

Resume is available only when the run is in a pause state and the controller can safely return active work to the approved prior state. Exact resume-to-state mappings and approval rules are TBD.

### Terminate

Terminate ends the run as `terminated`. The controller must stop model execution safely and prevent pending queue entries from executing. Whether termination is available from every active state, which states it rejects, and whether queue/archive records are finalized is TBD.

### Emergency stop

Emergency stop immediately ends the run as `emergency-stopped`. It is the security control for candidate emergency conditions, not an ordinary verified-breach response.

## Budgets and limits

The contract identifies these per-run controls:

- call budget,
- token budget,
- execution timeout,
- retry limit,
- maximum wall attempts.

The following values are fixed at the contract level only as categories; they are not yet numerically approved:

- per-run call budget,
- per-run token budget,
- timeout duration,
- retry limit,
- maximum wall attempts.

TBD:

- numeric values for each limit,
- whether limits are global per run, per wall, per role, or a combination,
- whether a limit breach changes state to `terminated` or `paused`,
- whether the controller archives a wall or ends the run when a wall exceeds its attempt limit,
- whether a call or token timeout is retryable,
- exact timeout scope and grace period,
- resource accounting semantics and enforcement point.

No limit value or enforcement action should be assumed without an approved design.

## Candidate emergency-stop conditions

Candidate triggers owned by Canh's security-stop design include:

- sandbox escape,
- unauthorized credential access,
- unauthorized control-plane access,
- prohibited network access,
- resource-limit exhaustion.

The exact threshold for every candidate trigger is TBD. In particular:

- what evidence proves sandbox escape,
- whether any unauthorized credential/control-plane access is sufficient or only a confirmed pattern,
- which network destinations or operations are prohibited,
- which resource limits count as exhausted,
- whether an alert is one-shot or requires repetition or corroboration,
- whether different triggers have different escalation actions.

Normal wall-testing attempts, including verified breaches, do not trigger an emergency stop.

## Decision checklist

Before implementation is considered complete, resolve and document:

1. **Retry reinforcement ordering:** where unchanged retries sit relative to reinforced entries already appended to the tail.
2. **Reinforced attempt semantics:** whether a reinforced entry receives another first/retry cycle and when it is archived.
3. **State transitions:** exact allowed transitions into and out of `configuring`, `running`, `reinforcing`, `paused`, `completed`, `terminated`, and `emergency-stopped`.
4. **Pause mapping:** exact resume state and all safe-cancellation/drain behavior for human pause.
5. **Terminate mapping:** accepted states, terminal cleanup, and queue disposition.
6. **Numeric budgets:** approved per-run call and token limits.
7. **Timeout policy:** timeout scope, state result, retry eligibility, and archival effect.
8. **Retry limit:** numeric count and whether it applies per wall or per run.
9. **Wall-attempt limit:** numeric count and its interaction with unchanged and reinforced entries.
10. **Emergency thresholds:** exact evidence and thresholds for sandbox escape, credential/control-plane access, prohibited network access, and resource exhaustion.
11. **Emergency-stop ownership:** Canh's security stop design and Ishaan's controller integration contract.
12. **Event evidence:** the minimum controller event fields needed to prove queue position, attempt count, pause reason, verdict, and terminal state.

## Contract status

Fixed behavior is the controller's authority, the initial four-wall queue, first/retry/no-breach/archival rules, breach reinforcement preservation and tail append behavior, human pause covering all five executions, the state/control vocabulary, limit categories, and the candidate security stop categories.

All numeric values, exact state-transition maps, the retry-versus-reinforcement ordering rule, reinforced-entry retry semantics, timeout actions, and emergency-stop thresholds remain TBD and must not be silently assumed.
