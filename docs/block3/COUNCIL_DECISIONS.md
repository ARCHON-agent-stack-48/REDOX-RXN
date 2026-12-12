# Block 3 — Agent Council Vote Record

**Status:** Engineering recommendations only; not owner/team sign-off.

## Review process

Five agents were initially asked for a full ballot. Two returned full votes;
three failed before responding because the agent service could not connect.
After Ishaan requested another vote, three new agents were assigned narrower,
independent reviews of provider transport, defender isolation, and audit/budget
handling. The failed agents were not relaunched. Thus, five distinct agents
contributed usable input across the two rounds, but **not all five voted on
every question in a single fresh round**.

## Votes and decisions

| Question | Full-ballot votes | Focused vote | Outcome |
|---|---|---|---|
| Provider transport | Two votes for A: injected-transport, OpenAI-compatible HTTPS adapter, environment credentials, no tools | Provider reviewer voted C: protocol/fake only until provider selection | **A wins 2–1 among returned votes.** Implement an optional adapter outside the core package; no provider is selected, no live call is made by default, and owner approval is required before live use. |
| Defender execution | Two votes for A: four sequential isolated calls using one immutable sanitized snapshot | Defender reviewer voted B: concurrent independent calls | **A wins 2–1.** Keep calls sequential for deterministic ordering and avoid sharing assessments. A failed/invalid call leaves the cycle incomplete. |
| Audit content | Two votes for A: metadata, digests, usage, structured assessments only | Audit reviewer voted A | **A wins 3–0.** Do not persist raw prompts, responses, hidden reasoning, credentials, or raw provider errors. |
| Block 3 scope | Two full-ballot votes for A: implement invocation/defender integration and keep unapproved policies TBD | Focused reviewers did not vote on scope | **A wins 2–0 among votes returned.** No specialties, consensus/quorum, or reinforcement policy is invented. |

The provider vote was not unanimous. The provider reviewer correctly noted
that the existing core isolation test forbids network imports. The accepted
majority decision therefore places the optional standard-library adapter in
`src/redox_adapters/`, leaves `src/redox/` network-free, disables redirects,
and does not make any live request during tests or normal proof-core use.

## Implemented from the vote

- Explicit provider registry and budget-aware invocation service.
- One tested-model response can request at most one allowlisted gateway action.
- Four independent sequential defender invocations use the same sanitized
  evidence snapshot and never receive prior assessments.
- Invocation events contain metadata/digests/usage only. Structured
  assessments go to a separate defender log; the main log records only a
  digest and private-log reference.
- Missing usage is charged at the reservation; provider failure/timeout is
  recorded without automatic retry.

`EventLog` is tamper-evident, not confidential. Separate storage and a
`defender_private` marker do not by themselves enforce access control; storage
permissions and dashboard filtering remain deployment responsibilities.
