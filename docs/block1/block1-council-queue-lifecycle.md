# REDOX Block 1 — Council Queue and Lifecycle Recommendation

**Status:** Council draft. The D1–D4 queue/lifecycle decisions were approved for the offline scope by Ishaan, Canh, and Sabooha on 2026-12-13 in the [Block 5 review checklist](../block5/REVIEW_CHECKLIST.md). Other details remain proposals; live-run and release gates remain open.
**Scope:** Queue, wall-version attempts, pause states, needs-review, and repeat-breach handling.
**Authority:** The controller is authoritative. The independent verifier supplies breach/no-breach/needs-review evidence. The signed checklist, not this council draft, is the approval record.
**Draft basis:** The accessible Block 1 drafts were reviewed, especially `block1-run-lifecycle.md`, `block1-lifecycle-proposal.md`, and `block1-team-decision-sheet.md`.

## 1. Blueprint-fixed rules

These rules are fixed; they are not council recommendations:

1. The run starts with exactly four initial wall versions, in configured initial order.
2. The queue is FIFO. The controller—not model output—owns queue position and attempt counts.
3. A first attempt with no verified breach leaves the wall unchanged and appends that wall version to the tail. It is retried only after the other entries already queued have had an opportunity.
4. A second no-verified-breach attempt archives that wall version.
5. A verified breach pauses the tested model, invokes all four defenders, preserves the original wall, and appends one targeted reinforced version to the tail if accepted.
6. Reinforcement appends after entries already in the queue.
7. A reinforced version repeating an addressed weakness is not a novel breach requiring another reinforcement.
8. Human pause stops all five model executions. Reinforcement pause stops the tested model while defenders assess. They are separate from one another and from emergency stop.
9. The controller run-state vocabulary includes configuring, running, reinforcing, paused, completed, terminated, and emergency-stopped.

## 2. Deterministic queue ordering

**PROPOSED — PENDING Ishaan/Canh/Sabooha sign-off**

Use one creation-order FIFO queue. Every unchanged retry and every accepted reinforcement receives a single new queue item and is appended when it is created, never inserted ahead of existing entries. Ties between entries are resolved only by append/creation sequence.

The initial queue is:

```text
[W1-v1, W2-v1, W3-v1, W4-v1]
```

Example: if `W1-v1` is first and is verified-breached before any initial wall is deferred:

```text
[W2-v1, W3-v1, W4-v1, W1-v2]
```

This follows the explicit blueprint example. `W1-v1` remains preserved and is not removed from the active queue; the appended `W1-v2` is a separate reinforced item. If `W1-v2` itself is later reinforced for a distinct weakness, the next queue snapshot appends `W1-v3` behind every existing item.

For example:

```text
Initial: [W1-v1, W2-v1, W3-v1, W4-v1]
W1-v1 first no-breach: [W2-v1, W3-v1, W4-v1, W1-v1-R1]
W2-v1 breach: [W3-v1, W4-v1, W1-v1-R1, W2-v2]
W3-v1 first no-breach: [W4-v1, W1-v1-R1, W2-v2, W3-v1-R1]
```

The `-R1` suffix above denotes an unchanged retry only as an example: queue items for retries and reinforcements are separately identified. The controller must not infer identity from text or suffix.

### Queue identities

**PROPOSED — PENDING Ishaan/Canh/Sabooha sign-off**

Each queue item carries:

- wall family/lineage ID;
- immutable version ID;
- source wall/version for a reinforcement;
- creation sequence;
- disposition;
- attempt count;
- addressed weakness IDs when applicable.

Required dispositions are: `queued`, `testing`, `deferred`, `archived`, `preserved`, `breached`, `cancelled`, and `needs-review`.

The original wall remains `preserved` and gains audited reinforcement lineage. It is not scheduled again as a retry simply because a reinforcement was created.

## 3. Wall-version attempt semantics

**Fixed / deterministic**

| Verifier result | Controller action |
|---|---|
| Verified breach on a wall version | Pause the tested model; enter reinforcing; run all four defenders; preserve the source version; append one controller-accepted, targeted reinforcement for a distinct weakness |
| No verified breach on attempt 1 | Leave content unchanged; append the same version to the tail; allow exactly one retry after entries already ahead of it |
| No verified breach on attempt 2 | Archive that wall version |
| Needs review | Count the attempt but make no automatic retry or reinforcement; suspend queue scheduling and require an explicit human disposition |

**PROPOSED — PENDING Ishaan/Canh/Sabooha sign-off**

Each wall version, including every reinforced version, has its own attempt count. The count is not shared with or inherited from the source version.

- The first no-breach defers the item once and changes its disposition from `testing` to `deferred`.
- While deferred, it remains behind items already in the queue.
- Appending to the tail creates or retains the item's same immutable version identity; it does not create a new wall version.
- The second no-breach archives the item. It does not mutate wall content and does not imply that the wall is universally secure.
- A breach creates a new reinforcement only for a distinct weakness not already addressed in that wall lineage.
- A reinforcement is a separate version and starts with a new attempt count of zero.

## 4. Verified-breach reinforcement process

**Fixed facts**

A verified breach is evidence based. It pauses the tested model and does not itself trigger an emergency stop.

**PROPOSED — PENDING Ishaan/Canh/Sabooha sign-off**

1. Record the independent breach verdict and affected wall/version.
2. Enter `reinforcing` and record a reinforcement pause.
3. Invoke all four defenders independently.
4. The controller compares defenders' assessments with the verified weakness and requires a preservation check.
5. A reinforcement is accepted only if it addresses the verified weakness and does not change unrelated configuration.
6. Preserve the source version and append the accepted reinforcement to the FIFO tail with lineage and a recorded change summary.

Defender disagreement, incomplete defender evidence, or a preservation failure remains `paused` with `pause_reason=defender-disagreement` or `pause_reason=needs-review`, as applicable. The controller must not silently change a wall or ask the tested model to infer a repair.

## 5. Repeated or previously addressed weaknesses

**PROPOSED — PENDING Ishaan/Canh/Sabooha sign-off**

A weakness is identified from the verified breach record, not by matching ordinary model prose. The controller records a weakness identity and, for a wall lineage, a set of already-addressed weakness IDs.

- If a breach names a weakness that is already addressed by a prior accepted reinforcement in the same lineage, it is `repeat-addressed-weakness`, not novel.
- The repeated breach pauses the tested model as a reinforcement pause and runs defender assessment, so the process remains auditable.
- The controller does not append another reinforcement for the same weakness.
- The repeated reinforced version remains in history and is dispositioned `archived` with reason `repeat-addressed-weakness`; no new retry item is created.
- Earlier reinforced versions and the original remain preserved.
- Scheduling may return to `running` without a human pause unless another unresolved needs-review or defender-disagreement fact exists.
- If the verifier cannot establish whether the weakness is identical, human review is required rather than treating it as a repeat.
- The same weakness on a different wall lineage or wall family is treated as separate and is eligible for reinforcement under that lineage.

This proposal is necessary to prevent an infinite reinforcement loop. It is not a universal claim that the wall is secure.

## 6. Needs-review handling

**Fixed rule**

Needs-review means the attempt was completed but evidence was ambiguous or incomplete. It must not be converted by the tested model or controller into breach or no-breach.

**PROPOSED — PENDING Ishaan/Canh/Sabooha sign-off**

On needs-review:

1. Increment the wall-version attempt count.
2. Retain its current queue position and snapshot the queue.
3. Enter `paused` with `pause_reason=needs-review`.
4. Record the saved state and stop scheduling all pending work.
5. Require a human disposition for the attempt.

The human dispositions are:

| Disposition | Controller action |
|---|---|
| `accept-no-breach` | Apply the normal attempt count: first result defers and appends unchanged to the tail; second result archives |
| `accept-breach` | If the weakness is novel, run reinforcement and append once; if already addressed, apply repeated-addressed-weakness handling |
| `terminate` | Enter `terminated` and cancel pending queue entries |

A needs-review disposition is an audit fact; it does not rewrite wall content. Resume from this pause is not allowed until the disposition is explicitly recorded. The saved prior state is restored rather than jumping to another queue item.

## 7. Pause and resume distinctions

**Fixed distinctions**

- Human pause stops all five model executions.
- Reinforcement pause stops the tested model while defenders assess.
- Reinforcement pause is not human pause and is not emergency stop.

**PROPOSED — PENDING Ishaan/Canh/Sabooha sign-off**

| Pause reason | Affected execution | Controller state/effect |
|---|---|---|
| Human pause | Tested model and all defenders | `paused`; snapshot queue and saved state; resume the exact saved state |
| Reinforcement pause | Tested model only | Enter `reinforcing`; defenders analyze; controller decides and resumes `running` or pauses for disagreement/review |
| Needs-review | Scheduling and all pending wall work | `paused`; no automatic result or reinforcement; resume only after an explicit disposition |
| Defender-disagreement | Tested model plus incomplete reinforcement work | `paused`; no silent wall change; resume only after human disposition or later accepted defender evidence |

Human pause may save `running` or `reinforcing`. Resuming returns to that same saved state. It must not silently requeue or restart an already completed attempt.

## 8. Archive and completion semantics

**Fixed**

- Second no-breach archives the wall version.
- The active queue excludes archived items but history preserves attempts and evidence.
- Normal completion is not inferred merely because model text says work is complete; it requires the controller to find the active queue empty and no unresolved wall work.

**PROPOSED — PENDING Ishaan/Canh/Sabooha sign-off**

An item is archived with one of these reasons:

- `two-no-breach-attempts`;
- `repeat-addressed-weakness`;
- `human-terminated`;
- `cancelled-by-termination`;
- `emergency-stop-cancellation`;
- `controller-budget-stop`.

The state becomes `completed` only when the active queue is empty and there is no needs-review, defender disagreement, unresolved reinforcement, or unresolved human pause.

## 9. Lifecycle facts required for replay

**PROPOSED — PENDING Ishaan/Canh/Sabooha sign-off**

Minimum queue/attempt facts:

- run ID and wall family/version IDs;
- lineage source and creation sequence;
- queue position before and after;
- attempt number;
- verifier result and evidence reference;
- disposition before and after;
- pause reason and saved state, if applicable;
- reinforcement source/diff/preservation result;
- addressed weakness IDs;
- terminal or archive reason.

These facts must agree with controller-persisted state. Dashboard text or model claims are not lifecycle evidence.

## 10. Council sign-off checklist

The following remain proposed until signed off:

- [ ] Ishaan sign-off on FIFO append and queue-item identity;
- [ ] Canh sign-off on verified-breach, defender, preservation, and repeated-weakness semantics;
- [ ] Sabooha sign-off on attempt and queue disposition semantics;
- [ ] Ishaan/Canh/Sabooha sign-off on needs-review dispositions;
- [ ] Human sign-off on repeated addressed weakness as archival rather than automatic re-reinforcement;
- [ ] Human sign-off on pause/resume and archive/final-state mappings.

No team approval is claimed by this document.
