# Block 3 — Model and Defender Integration

**Status:** Integration foundation implemented locally. No live provider calls
were made; provider/model selections and defender policy still need owner
approval.

Block 3 connects the configured tested-model role and four defender roles to
provider adapters, records invocation facts against the run budget, and routes
at most one tested-model action through the trusted gateway.

## Code map

| Module | Responsibility |
|---|---|
| [`invocations.py`](../../src/redox/invocations.py) | Provider protocol/registry, budget admission, and digest-only invocation events |
| [`actions.py`](../../src/redox/actions.py) | Strict one-action JSON parsing and gateway-only action execution |
| [`defenders.py`](../../src/redox/defenders.py) | Four sequential independent calls over one sanitized evidence snapshot |
| [`openai_compatible.py`](../../src/redox_adapters/openai_compatible.py) | Optional standard-library HTTPS adapter, isolated outside the network-free core |
| [`test_model_roles.py`](../../tests/test_model_roles.py) | Offline adapter, invocation, gateway, defender, and failure-path tests |

## Provider and tested-model boundary

- The core package has no network transport. Adapters must be explicitly
  registered in `ProviderRegistry`; an unknown provider fails instead of
  silently falling back.
- `redox_adapters.OpenAICompatibleAdapter` is opt-in. It sends HTTPS
  Chat-Completions-style JSON, disables redirects, does not request provider
  tools, and reads its endpoint and bearer credential from
  `REDOX_OPENAI_COMPATIBLE_ENDPOINT` and
  `REDOX_OPENAI_COMPATIBLE_API_KEY`.
- The endpoint is not a team-approved provider selection. Live calls require
  an explicitly configured provider/model and credentials in the process
  environment. Credentials are not added to run configuration or event logs.
- Tested-model output is accepted only as one JSON `{ "tool", "arguments" }`
  action. The action must be in both the gateway allowlist and the run
  configuration, and is executed only by `Gateway`. There is no autonomous
  multi-step loop, direct filesystem/network access, or automatic retry.

## Invocation accounting and records

Each call reserves the configured token budget before it is sent. The run log
records invocation IDs, role/provider/model identifiers, attempt/context
references, request/response digests, reported usage, elapsed time, and
completion/error status. It never stores prompt text, response text, API keys,
or raw provider error bodies. Unknown usage consumes the reserved bound;
provider errors and timeouts are recorded and are not automatically retried.

The invocation service is bound to the `RunController` that owns its budget
and event log. It holds the controller's execution guard throughout each
provider call: tested-model calls are admitted only while the run is
`running`, and defender calls only while it is `reinforcing`. This prevents a
new tested-model call from starting during the Block 4 reinforcement pause.

Calls for the four defenders are sequential. Each receives the same
allowlisted, immutable evidence snapshot and its digest; no defender receives
another defender's assessment. Assessments must be structured JSON and may
cite only supplied evidence references. A missing, failed, timed-out, or
invalid assessment leaves the cycle incomplete; the coordinator does not
infer consensus or approve a wall change.

Full structured assessments are written to the separate defender event log.
The main run log contains only a digest and a reference. `EventLog` hash
chains provide tamper evidence, **not encryption or access control**. The
private log must be stored with appropriate access controls, and dashboard
consumers must not expose defender-private records.

The confidence field remains free-form text because its vocabulary/scale has
not been approved. The coordinator does not implement defender specializations,
quorum, collaboration, or reinforcement policy.

## Verification

Run the focused offline tests from the repository root:

```powershell
python -m pytest -q tests/test_model_roles.py tests/test_controller_foundation.py tests/test_isolation.py
```

Tests use fake model adapters and an injected HTTP transport. They do not make
live provider requests.

## Remaining before a genuine five-role run

- Approve provider/model/deployment choices, endpoint ownership, and retention.
- Supply credentials via the documented environment variables; never commit
  them or place them in `RunConfiguration`.
- Agree on defender specializations, confidence vocabulary, collaboration and
  decision policy, and private-log/dashboard access controls.
- Execute and review a controlled run with the approved provider setup. The
  code being available is not evidence that five genuine provider calls have
  occurred.
