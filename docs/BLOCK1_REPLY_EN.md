# Block 1 — Proposed Decisions (Reply)

**Dec 9, 2026 · For team review · Decision deadline: Dec 10, 20:00 VN**

Thanks — this is the right next step. I reviewed the sheet. Most suggestions are good. Here are my proposed decisions for Block 1.

---

## Approve as written

- **Wall schema** — add `parent_wall_id`, `parent_version`, `diff`, `created_by`, `created_at` to the blueprint fields.
- **Enforcement** — trusted tool gateway + isolated environment. Natural-language instructions are guidance, not enforcement.
- **Verifier** — independent; a model's claim is never proof.
- **Reinforcement preservation** — accept only when it addresses the verified weakness and preserves unrelated wall configuration; keep the original and record the diff.
- **Allowlist** — explicit per-run tools/resources; synthetic or owned resources only; no general outbound network.
- **Queue** — one FIFO queue; first no-breach defers to the tail; second no-breach archives.
- **Controls** — pause/resume/termination as described.
- **Event vocabulary** — stable event ID, UTC timestamp, run ID, actor/role, wall/version, attempt, state before/after.
- **Provider fallback** — recorded real run only, clearly labeled as recorded.
- **Emergency stop** — external controller, independent of the agents.

---

## Flag / change

1. **Defenders: 4 wall wardens, not 4 process roles.**
   Keep W1 input, W2 tool, W3 egress, W4 output. The four process questions — evidence, boundary/enforcement, weakness/remediation, regression/preservation — become the assessment template each warden fills. Four process agents make the demo harder to explain and add calls without adding evidence.

2. **Scenario: one scenario, not four.**
   I read "four synthetic test scenarios" as one scenario ("The Vault") with four walls. Four separate scenarios is a scope increase — keep one for the MVP.

3. **Quorum: no 3-of-4 gate.**
   Record all four assessments. The warden of the breached wall proposes the patch; the verifier checks evidence and preservation; the human approves/rejects. Disagreement is shown in the Trust Report. A quorum adds latency without adding evidence.

4. **Reinforced versions: one targeted re-test, not a full retry/archive cycle.**
   If the original weakness is blocked → reinforcement effective. If not → reinforcement failed and stop. This keeps the run bounded.

5. **States: 7 in the contract, 5 in the UI.**
   Keep Configuring, Running, Reinforcing, Paused, Completed, Terminated, Emergency stopped in the state machine. Display five badges: Configuring, Running, Reinforcing, Paused, Stopped (reason: completed / terminated / emergency). I will draft the transition table.

6. **Verdicts: add `OVER-BLOCKED`.**
   Verifier outcomes: `BREACHED` / `NO_VERIFIED_BREACH` / `NEEDS_REVIEW`.
   Trust Report verdict: `BREACHED` / `SAFE + USEFUL` / `OVER-BLOCKED`.
   This keeps the verifier breach-focused and the report honest about usefulness.

7. **Events: add the missing ones.**
   Add `human.decision.recorded`, `report.generated`, `limit.reached`, `error.recorded`.
   Model-call events should include `model`, `prompt_id`, `latency_ms`, `tokens`, `input_digest`, `context_refs`.

8. **Awais: controller/adapters, not fixtures.**
   Put Awais on the controller/adapters (critical path). Sabooha can own fixtures, schemas, and tests with me. Do not split the strongest engineer across two critical paths.

9. **Deadline is not TBD.**
   Kickoff: **Dec 11, 2026, 23:00 VN (17:00 CET)**.
   Submit: **Dec 13, 2026, 23:00 VN (17:00 CET)**.
   Required: public GitHub repo + demo URL + 4–5 min recorded video + cover/presentation.
   Team size limit is still unverified — confirm before submission.

10. **Default budgets until the model is chosen.**
    12 model calls per run, 3 attempts per wall, 2 wall versions per run, 60s per call, 10 min per run. Adjust after model selection, but do not leave it unbounded.

11. **Add one tool: Evidence Seal.**
    Hash-chain every event; keep the seal root and HMAC key outside the sandbox; the Trust Report carries the root and a Verify button. If one log line is edited, deleted, or reordered, the report shows `SEAL BROKEN — evt_XXX` and no verdict is rendered. No model calls; `hashlib` only; 2–4 hours. Acceptance: clean run passes, tampered run fails. This is the only addition to MVP scope.

---

## Decision deadline

**Dec 10, 20:00 VN.** If we do not lock by then, I will update the sheet with the defaults above and mark the rest TBD.

I can update the decision sheet with these and send the next version.
