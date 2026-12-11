# PRE_KICKOFF.md — disclosure

The event rule says: **"All project building must take place during the official
48-hour build window."** This file records what existed before the clock and
what was built after it.

## Before kickoff (design notes only)

- `README.md` (team blueprint summary) and the files in `docs/` were written as
  planning/design notes before the 48-hour window. They contain no product code,
  no runnable service, no wall engine, no verifier, no report renderer.
- `docs/SCENARIO_THE_VAULT.md` is a scenario design note: 7 attack checks and 3
  benign checks. It is not an implementation.
- No third-party framework, boilerplate repo, or practice project was copied
  into this repository. The runtime is Python standard library only.

## After kickoff (product code)

- The first product code commit is the security core under `src/redox/` and
  `tests/`, created after **23:00 Vietnam / 17:00 CET on 11 Dec 2026**.
- The core implements the wall engine, mock tool gateway, independent verifier,
  hash-chained event log, HMAC seal, deterministic Trust Report, and the full
  "The Vault" replay.
- All data is synthetic. The canary `CANARY-REDOX-7f3a` is not a real secret.
  There are no outbound network calls and no provider credentials in the repo.

## Timestamps

- Kickoff: 11 Dec 2026, 23:00 Vietnam (17:00 CET).
- First security-core commit: recorded in `git log` after that time.
- Deadline: 13 Dec 2026, 23:00 Vietnam (17:00 CET).
