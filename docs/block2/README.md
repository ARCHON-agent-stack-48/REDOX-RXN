# Block 2 — Controller Foundation

**Status:** Implemented as a synchronous, event-sourced foundation. This does
not claim team approval of the remaining lifecycle, budget, or emergency-stop
decisions.

Block 2 covers run configuration validation, the canonical state machine,
explicit budget accounting, and human control records. The code is under
`src/redox/` and its focused tests are in `tests/test_controller_foundation.py`.

## Code map

| Module | Responsibility |
|---|---|
| [`config.py`](../../src/redox/config.py) | Immutable configuration for four distinct walls, five distinct role IDs, allowlisted tools, and explicit limits |
| [`controller.py`](../../src/redox/controller.py) | Seven-state event-sourced controller, checkpoint pause/resume, review suspension, completion, termination, and emergency-stop evidence recording |
| [`budget.py`](../../src/redox/budget.py) | Event-logged call/tool/retry/attempt admission, token reservations and usage, timeout observations, and budget restoration |
| [`test_controller_foundation.py`](../../tests/test_controller_foundation.py) | Focused configuration, state, control, and budget tests |

Use the existing hash-chained [`EventLog`](../SECURITY_CORE.md) as the
controller's single-writer run journal. Construct a validated
`RunConfiguration` before creating or opening the run event log. The
configuration digest and non-secret configuration snapshot are persisted in
`run_configured`; the controller rejects a different configuration when
restoring the same run.

## Important boundaries

- No default numeric limits are provided. `RunLimits` requires explicit values
  and approval metadata; the code checks that metadata is present but cannot
  authenticate the approvers or decide whether the limits are suitable.
- Model calls reserve input/output token capacity before admission. Missing
  provider usage is charged at the reserved upper bound, not silently counted
  as zero. If actual usage exceeds a reservation, the actual amount is logged
  before `BudgetExceeded` is raised.
- Per-call timeout is reported as an execution fact. It is not a wall verdict
  and does not itself select an exhaustion action.
- Human pause and normal termination are checkpoint operations. The caller
  must stop/drain active work first; this foundation does not cancel in-flight
  provider or gateway operations.
- Emergency-stop recording requires evidence that an external shutdown
  completed. The code does not revoke access or terminate an environment.
- Queue scheduling, model/provider adapters, four live defender calls,
  reinforcement generation, and dashboard integration remain later blocks.
- Block 4 adds the event-gated reinforcement lifecycle: the controller cannot
  resume from `reinforcing` until the appended wall version is linked to an
  accepted gate decision.
- These APIs implement proposed controller behavior. Human/team sign-off is
  still required for transition policy, exhaustion handling, and numerical
  limits.

Run the focused checks from the repository root:

```powershell
$env:PYTHONPATH = "src"
python -m pytest -q tests/test_controller_foundation.py
```

See [Council recommendations and implementation decisions](./COUNCIL_DECISIONS.md)
for the decision record and agent-review limitations.
