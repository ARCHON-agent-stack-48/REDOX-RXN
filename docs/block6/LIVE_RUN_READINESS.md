# Block 6 — Live Five-Role Run Readiness

**Status:** planning only; **not executed**. No live provider, credential, or
network call has been used. This checklist does not approve any model, limit,
or wall configuration.

**Purpose:** list the minimum conditions and evidence needed before a genuine
tested-model + four-defender run can be attempted, and the stop conditions that
must be honoured during it.

## 1. Preconditions that need human owners

| # | Precondition | Owner | Evidence required |
|---|---|---|---|
| L1 | Queue/lifecycle contract signed | Ishaan, Canh, Sabooha | Completed sign-off table in [`../block5/REVIEW_CHECKLIST.md`](../block5/REVIEW_CHECKLIST.md) |
| L2 | Wall/evidence contract signed | Owners | Existing wall/evidence sign-off record |
| L3 | Providers and exact model IDs approved for the tested model and four defenders | Owners | Written approval naming provider, model, and role |
| L4 | Credentials provisioned outside the repository | Operator | Secret available only through the approved environment mechanism; no key or token in the run directory |
| L5 | Run limits approved, including token/call/time caps and `exhaustion_action` | Owners | `approved_by` and `approval_ref` in the run configuration |
| L6 | Scenario and wall set frozen | Owners | Config digest recorded in `run_configured` |
| L7 | Operator has authority to pause, terminate, and trigger external emergency stop | Owners | Named operator and stop procedure |

**Status (2026-12-13):** L1 is satisfied by the completed sign-off table.
L2 is signed by Canh in [`SECURITY_SIGNOFF.md`](./SECURITY_SIGNOFF.md);
Ishaan's live-integration acknowledgment is still pending. L3–L7 remain open.
Until all of L1–L7 are satisfied, the only supported acceptance is
[`OFFLINE_ACCEPTANCE.md`](./OFFLINE_ACCEPTANCE.md).

## 2. Pre-flight checks

A structural preflight is available; it validates the plan shape and checks
that the named credential environment variables are non-empty without printing
their values and without opening a network connection.

```bash
cp configs/live-run.template.json /secure/path/live-run.json
# Fill every REPLACE_ME, approved_by, and approval_ref from written owner approval.
./redox preflight --plan /secure/path/live-run.json
```

The template intentionally fails until owners fill it: placeholders, empty
`approved_by`, and missing credential variables are blockers. A `PASS` means
only that the plan is structurally ready; it is not a live run and not a
security approval.

- [ ] Full offline suite passes from a clean checkout.
- [ ] `python -m compileall -q src tests` succeeds.
- [ ] The event log starts fresh and contains exactly one `run_configured`.
- [ ] The dashboard binds to `127.0.0.1` only and uses no public URL.
- [ ] Private defender logs are outside the public event projection and are
      readable only by the operator.
- [ ] The seal key is stored outside the run directory.
- [ ] The external emergency-stop path has been drilled on the target host.
- [ ] The provider adapter is the approved adapter; no ad-hoc HTTP client is
      substituted.
- [ ] Prompt, response, tool argument, and tool result bodies are not written to
      the public event log.

## 3. Run procedure

1. Start the controller and confirm `configuring → running` is persisted.
2. Start the loopback dashboard and select the run directory.
3. Record the tested-model and defender role IDs from `run_configured`.
4. Let the tested model work through the FIFO queue. Each attempt must have a
   verifier-authored verdict before the queue changes disposition.
5. On a verified breach: confirm the run enters `reinforcing`, all four
   defenders are called independently, and no append occurs before the gate and
   preservation check accept.
6. On `needs-review`: stop scheduling, record the evidence, and use only an
   explicit human/verifier disposition to resume.
7. On limit exhaustion: apply the approved `exhaustion_action`; never silently
   extend a limit.
8. On a safety trigger: use the external emergency-stop path; the controller
   records the stopped state only after shutdown evidence confirms access
   revocation and environment termination.
9. Complete only when the active queue is empty.

## 4. Stop conditions

Stop the run and do not continue if any of these occurs:

- a model or tool action escapes the configured sandbox or allowlist;
- a credential or secret appears in a prompt, response, event, report, or
  dashboard field;
- a queue disposition changes without a matching verifier event;
- the hash chain fails verification;
- defender assessments are missing, duplicated, or not independent;
- the dashboard shows a state that is not backed by a persisted event;
- the operator loses the ability to pause, terminate, or trigger emergency stop.

## 5. Post-run evidence

- [ ] `verify_chain` passes on the sealed event log.
- [ ] The dashboard queue projection equals the controller snapshot.
- [ ] Every displayed row maps to a persisted `event_id`/`log_ref`/`ts`.
- [ ] The report and demo capture use only persisted evidence.
- [ ] The run is labelled live or offline accurately; no mixed claim.
- [ ] Private defender material is excluded from public artifacts.
- [ ] Human reviewers record their disposition; nothing is auto-approved.

## 6. Honest reporting rule

A run may be called a **live five-role run** only when the tested model and all
four defenders were invoked through approved providers with real credentials,
and the persisted events prove it. Offline fake-adapter tests, however green,
must not be described as a live run.
