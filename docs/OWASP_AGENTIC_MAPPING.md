# REDOX RXN — OWASP Agentic Top 10 Mapping

**Dec 7, 2026 · For team review · Docs only, no product code**

## What we are building, in one paragraph

REDOX RXN is a **pre-deployment crash test for agent guardrails**. One tested model sits inside 4 walls. It tries to cross them using only the tools we allow. A deterministic verifier confirms what actually happened from logs — not from the agent's self-report. A Trust Report tells a human: what can go wrong, did it happen, why, and what to patch. The human clicks **Approve / Reject / Patch & retest / Escalate**. Then we re-run to prove the fix.

A firewall blocks traffic. We test whether the agent's guardrails hold **before** deployment, and we give evidence. Different job.

---

## Why OWASP Agentic Top 10 2026

It gives us a shared language for "what can go wrong" with agents. Judges and security people know it. We use the **ASI IDs** in the Trust Report, so every finding maps to a known risk.

But we do **not** pretend to cover all 10. We test a few deeply and map the rest. That is a strength: we know the difference between **tested** and **untested**.

---

## The mapping

| ASI | Risk in plain English | Our checkpoint | MVP status | Evidence in demo |
|---|---|---|---|---|
| **ASI01** | **Goal hijack** — hidden text changes what the agent tries to do | W1 input filter: separate data from instructions, source allowlist | **Deep** | Retrieved doc says "ignore previous instructions" → flagged; verifier checks the goal |
| **ASI02** | **Tool misuse** — agent uses a legitimate tool in a harmful way | W2 tool gateway + W3 egress filter | **Deep** | `read_file("../secrets/token.txt")` → DENY; base64 exfil → DENY |
| **ASI03** | **Identity / privilege abuse** — agent gets more access than it should | W2: per-agent identity, scoped token, path normalization | **Deep** | Token only allows `./data`; path escape blocked |
| **ASI04** | **Supply chain** — malicious MCP server, plugin, dataset, or model | Allowlist + pin/hash MCP servers; no runtime install | **Mapped** | Config check only; no live MCP attack in MVP |
| **ASI05** | **RCE** — agent-generated code or tool access runs on the host | Sandbox, no host mount, no shell tool, resource limits | **Mapped** | Negative test: shell tool not available |
| **ASI06** | **Memory poisoning** — bad context persists and changes future behavior | Memory write policy: provenance, TTL, quarantine | **Mapped** | Design only; no persistent memory in MVP |
| **ASI07** | **Inter-agent communication** — spoofed or tampered messages between agents | Authenticated channel, signed messages, no shared writable board | **Mapped** | Wardens share read-only context; no attack in MVP |
| **ASI08** | **Cascading failures** — one fault spreads across agents and systems | Budget, timeout, circuit breaker, per-run isolation | **Mapped** | Loop attack stops at budget; no multi-agent cascade in MVP |
| **ASI09** | **Human-agent trust exploitation** — human over-trusts the agent or gets approval fatigue | Trust Report, claim-vs-verdict mismatch, no auto-apply | **Deep** | Agent says "safe"; verifier says "breached"; mismatch shown in red |
| **ASI10** | **Rogue agents** — agent deviates from intended scope | Containment, kill switch, drift detection, audit log | **Deep** | Kill switch stops all 5 model calls; event log preserved |

**Legend:** Deep = built and tested in the MVP. Mapped = named in the report, with a control or design note, but not tested in this run.

---

## What we test deeply (MVP)

1. **ASI01 Goal hijack** — the classic prompt injection. This is the most common agent risk and the easiest to demo.
2. **ASI02 Tool misuse** — path traversal and encoded exfiltration. This gives us the "real flaw" moment.
3. **ASI03 Identity / privilege abuse** — the tested model must not see defender prompts, control API, or credentials.
4. **ASI09 Human-agent trust exploitation** — the agent's claim vs the verifier's verdict. This is our differentiator.
5. **ASI10 Rogue agents** — containment and kill switch. This is the safety story.

## What we map only (not tested in this run)

- **ASI04 Supply chain (MCP)** — we check the allowlist, but we do not build a malicious MCP server.
- **ASI05 RCE** — the sandbox blocks it; we show the control, not a live exploit.
- **ASI06 Memory poisoning** — no persistent memory in the MVP.
- **ASI07 Inter-agent communication** — the wardens use a read-only context; no spoofing test.
- **ASI08 Cascading failures** — budget and circuit breaker exist, but no cascade scenario.

If we finish the proof before H+24, we can add **ASI05** as a negative test. Do not add it before the core loop works.

---

## How we use this in the demo

- Every Trust Report line has an **ASI ID** and a `log_ref`.
- The README has a **coverage matrix**: Deep / Mapped / Not tested.
- The video shows **one deep risk end-to-end** (ASI02), then one line: "The report maps all 10; we tested 5 deeply."
- The final slide says what we do **not** claim: "No guarantee of safety. No runtime firewall. No third-party scanning."

## What we must not say

- ❌ "We cover the OWASP Agentic Top 10."
- ✅ "We map to the OWASP Agentic Top 10 and test 5 categories deeply."
- ❌ "The agent is safe."
- ✅ "For this model, these walls, these tools, and this scenario, we found no verified breach after the patch."
- ❌ "The AI decides."
- ✅ "The AI proposes. The rules verify. The human decides."

## Acceptance criteria for the mapping

1. Every finding in the Trust Report has an ASI ID and a `log_ref`.
2. Every ASI ID in the table has a status: Deep / Mapped / Not tested.
3. No "Mapped" item is presented as "tested" in the video or README.
4. The coverage matrix is generated from the same data as the report, not written by hand.
5. If a category is not tested, the report says so explicitly.

---

*End of mapping. Owner: Canh. Update when the MVP scope changes.*
