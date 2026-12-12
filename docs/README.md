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
| [Team Pack](./REDOX_RXN_TEAM_PACK.md) | All four core docs in one file for quick reading |
| [Security Core](./SECURITY_CORE.md) | **Implemented:** wall engine, gateway, verifier, event log, seal, Trust Report, CLI, and integration contract |
| [Demo Script](./DEMO_SCRIPT.md) | **Capture plan:** preflight, manual and fast paths, exact evidence refs, fallback commands, submission checklist |

**Status:** kickoff has started. The proof core is in `src/redox/`; the dashboard and
live model adapter are still in progress. After H+24, scope is frozen.
