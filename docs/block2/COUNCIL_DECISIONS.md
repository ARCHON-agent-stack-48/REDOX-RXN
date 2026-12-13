# Block 2 — Council Review and Implementation Decisions

**Status:** Engineering proposal implemented locally; **not team-approved**.

The user requested five independent reviews. Five agents were launched:
three returned substantive reviews (configuration, budgets, and controls);
the state-contract and integration-review agents failed before returning
content because the agent-routing service was unavailable. The available
reviews are useful recommendations, not a five-agent consensus or owner
approval. No agent changed project files.

## Recommendations incorporated

1. **Configuration:** validate four distinct initial wall IDs, five distinct
   role IDs (one tested-model slot and four defender slots), and only tools
   implemented by the trusted gateway. Keep the configuration immutable and
   bind it to a digest in the run event history.
2. **Budgets:** require explicit limits rather than invented defaults; account
   separately for model calls, calls per role, tool calls, input/output tokens,
   call/run time, retries, and attempts per wall version. Reserve token capacity
   before a model call. Unknown provider usage is charged at its reserved
   bound; it is not treated as zero.
3. **Controls:** preserve the seven blueprint states; human pause and review
   suspension save the exact active state. Treat pause and termination as
   safe-checkpoint operations in this synchronous foundation. Terminal states
   cannot resume.
4. **Failure semantics:** a timeout or incomplete usage is an execution/budget
   fact, not a breach verdict. Budget exhaustion raises a typed error after
   recording observed usage; this foundation does not invent an automatic
   pause/termination policy.
5. **Emergency stop:** record the terminal state only after the external
   controller's shutdown evidence exists. The controller module does not claim
   to perform the external revoke/kill operation.

## Decisions embodied in the code

| Topic | Implemented behavior | Status |
|---|---|---|
| Initial setup | Exactly four unique wall IDs, one tested-model config, four distinct defender configs, and a non-empty gateway-supported tool allowlist | Proposed; verify against final owner-approved schemas |
| Run states | `configuring`, `running`, `reinforcing`, `paused`, `completed`, `terminated`, `emergency-stopped` | Names fixed by blueprint; transition details pending owner sign-off |
| State history | Hash-chained events record state before/after; a configuration digest/snapshot is checked on restore | Implemented in this foundation |
| Human pause | Requires an existing safe-checkpoint event, records all five affected role IDs, saves the exact active state | Checkpoint is a caller precondition; this code cannot interrupt in-flight work |
| Resume | Restores the saved state; a review pause requires an event-backed disposition | Proposed; exact disposition policy remains open |
| Reinforcement | Entering requires evidence references; returning to `running` requires a recorded `reinforcement_appended` event | Does not create or validate the reinforced wall/queue entry |
| Completion | Requires the caller's active-queue count to be zero | Queue was not implemented in Block 2; the Block 5 queue now owns this count |
| Termination | Irreversible terminal state; active work requires a checkpoint reference | Safe-stop execution itself remains an integration responsibility |
| Emergency stop | Requires evidence refs and a recorded completed external shutdown event | Trigger thresholds and independent shutdown implementation remain Canh's responsibility |
| Limits | Explicit values and approval reference required; no numeric defaults | Approval metadata presence is validated, not cryptographically authenticated |
| Token usage | Capacity reserved before calls; unknown usage consumes the reserved bound; over-reservation records actual usage then raises | Provider adapter must supply enforceable token ceilings |
| Exhaustion | Typed `BudgetExceeded`, with the attempted/observed fact preserved where the operation already occurred | No automatic run-state action is selected |

## Out of scope

Block 2 does not implement the wall queue, provider/model calls, tool execution,
defender orchestration, verifier integration, reinforcement lifecycle, or
external emergency-control operation. These must be connected by later blocks
without presenting this foundation as a complete five-role product.

**Current status:** later blocks now provide the model/defender integration
(Block 3), reinforcement lifecycle (Block 4), queue and dashboard (Block 5), and
offline acceptance (Block 6). This block record remains a scope statement; it is
not a claim that the whole product is live or approved.

## Required human decisions before live use

- Approve transition and review-disposition rules with the owners.
- Supply owner-approved limits and confirm the per-role/global scopes.
- Confirm treatment of partial provider usage and timeout/exhaustion actions.
- Define and verify the external emergency controller's evidence, trigger
  thresholds, and shutdown behavior.
- Confirm the final wall schema and adapter mapping before replacing the
  `WallConfig` identifiers with full wall snapshots.
