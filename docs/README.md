# REDOX RXN — Working Docs

Team working documents for the 48-hour build. The product overview is in [`../README.md`](../README.md); the implemented wall/run/event contract is in [`./SECURITY_CORE.md`](./SECURITY_CORE.md), and Ishaan's Block 1 contract drafts are indexed in [`./block1/`](./block1/).

| Document | What it covers |
|---|---|
| [Team Brief (EN)](./TEAM_BRIEF_2026-12-07.md) | The idea in detail: incidents, attack surface, why now, architecture, The Vault, OWASP, build order |
| [Bản tiếng Việt](./Y_TUONG_REDOX_RXN_VI.md) | Cùng nội dung với bản tiếng Anh |
| [Scenario "The Vault"](./SCENARIO_THE_VAULT.md) | The 7 attack checks, 3 benign checks, scorecard `4/7 → 0/7`, demo capture order |
| [OWASP Agentic Top 10 Mapping](./OWASP_AGENTIC_MAPPING.md) | What we test deeply, what we map only, what we must not claim |
| [Product Principles](./REDOX_RXN_PRINCIPLES_EN.md) | The design rulebook: AI proposes, rules verify, human decides |
| [Block 1 Reply](./BLOCK1_REPLY_EN.md) | Proposed decisions on the Block 1 team decision sheet |
| [Ishaan's Block 1 Contract Proposal](./BLOCK1_ISHAAN_CONTRACT_PROPOSAL.md) | Proposed wall, defender, queue, state/event, budget, and integration decisions; pending owner sign-off |
| [Ishaan's Block 1 document index](./block1/README.md) | All 16 local Block 1 documents, including council reviews and sign-off materials |
| [Ishaan's Block 2 controller foundation](./block2/README.md) | Controller config, state, budget and human-control implementation status |
| [Ishaan's Block 3 model/defender integration](./block3/README.md) | Provider adapter boundary, gateway-routed model actions, and independent defender calls |
| [Block 3 council decision record](./block3/COUNCIL_DECISIONS.md) | Agent vote totals, adopted implementation decisions, and remaining approvals |
| [Ishaan's Block 4 adaptive lifecycle](./block4/README.md) | Verified-breach pause, four-assessment gate, and append-only reinforcement lifecycle |
| [Ishaan's Block 5 dashboard](./block5/README.md) | Local read-only event projection and its security/queue limitations |
| [Block 5 queue event contract](./block5/QUEUE_EVENT_CONTRACT.md) | **Implemented offline:** FIFO queue item/order/status events and dashboard projection; signed off 2026-12-13 |
| [Block 5 review checklist](./block5/REVIEW_CHECKLIST.md) | **Start here:** one-page approve-or-change checklist and signed sign-off block |
| [Block 5 dashboard view model](./block5/DASHBOARD_VIEW_MODEL.md) | **Signed off 2026-12-13:** `redox.dashboard.v1` payload, field mapping, ordering/redaction rules |
| [Block 6 offline acceptance](./block6/OFFLINE_ACCEPTANCE.md) | **Offline only:** requirement-to-test matrix, reproduced commands, and explicit non-claims |
| [Block 6 security sign-off](./block6/SECURITY_SIGNOFF.md) | **Signed offline scope:** walls, allowlist, verifier, isolation, dashboard/preflight review; live run not approved |
| [Block 6 live-run readiness](./block6/LIVE_RUN_READINESS.md) | **Not executed:** preconditions, offline plan preflight, stop conditions, and evidence required before a live five-role run |
| [Team Pack](./REDOX_RXN_TEAM_PACK.md) | All four core docs in one file for quick reading |
| [Security Core](./SECURITY_CORE.md) | **Implemented:** wall engine, gateway, verifier, event log, seal, Trust Report, CLI, and integration contract |
| [Demo Script](./DEMO_SCRIPT.md) | **Capture plan:** preflight, manual and fast paths, exact evidence refs, fallback commands, submission checklist |

**Status:** the proof core, offline model/defender integration, event-gated Block 4 lifecycle foundation, the Block 5 queue-event backend, and the local read-only dashboard with queue rendering are in `src/redox/`; the optional HTTPS adapter is isolated in `src/redox_adapters/`. No live provider calls have been made. The queue/lifecycle/dashboard contract is signed for the offline scope; `controller_budget_stop` wiring, the live orchestration loop, and a genuine live five-role run remain outstanding.
