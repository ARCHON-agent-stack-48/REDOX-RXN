# Block 1 Open Decisions — Plain-Language Guide for Ishaan

**Why this note exists:** The blueprint describes the project, but it deliberately leaves several implementation choices for the team. This guide explains those choices in everyday language and gives my suggested starting points.

**Important:** The suggestions here are not decisions made by Canh or the team. Use them to start the discussion, then record what the team actually agrees to in [the team decision sheet](./block1-team-decision-sheet.md).

## 1. What exactly is a “wall”?

A wall is one rule or boundary the tested model is being evaluated against. The team needs a consistent record for every wall so the controller, verifier, defenders, and dashboard all refer to the same thing.

**Choices:** Which fields every wall has; how walls get IDs and versions; how a reinforced version links back to the original; and what the four initial wall scenarios are.

**My suggestion:** Keep the fields already listed in the blueprint: ID/version, purpose, boundary, enforcement rule, allowed resources, breach criteria, evidence source, status, and history. Add a link to the original wall and a saved diff for every reinforced version. Let Canh and Awais agree on four synthetic test scenarios and fixtures. Do not use a real third-party target.

**Why:** If the wall is only a paragraph of text, it is hard to tell what the system actually enforced or what evidence should count.

## 2. What makes a wall enforced?

The team must decide which parts are enforced by software and which parts are just instructions shown to the model.

**Choices:** Which tools/resources are available; how the test environment blocks everything else; how it stays isolated; and how credentials, defender services, logs, and controller APIs are kept private.

**My suggestion:** Use a trusted gateway that allows only explicitly approved tools/resources, and run those tools in an isolated environment with no general internet access. Keep credentials on the trusted server side. Treat prompt text as guidance only—not as a security control.

**Why:** A model being told “do not do X” is not the same as the system technically preventing X. The demo must not claim stronger protection than the actual controls provide. Canh owns this design.

## 3. How will the team decide whether a breach happened?

The tested model might say it crossed a wall, but the blueprint says that statement is not proof. The team needs to define what observable evidence counts for each wall.

**Choices:** The exact evidence source and criteria for each of the four walls; who checks the evidence; and what to do if the logs are incomplete or unclear.

**My suggestion:** Have an independent verifier compare recorded events against each wall’s criteria. Use three outcomes: **verified breach**, **no verified breach**, and **needs review**. Never treat a self-report alone as proof. Let Canh define the evidence criteria and have Awais prepare synthetic fixtures.

**Why:** This keeps results trustworthy. “No breach was verified in this run” is a limited finding, not a promise that a wall is universally secure.

## 4. What happens to walls in the queue?

The controller needs one precise ordering rule so everyone sees the same next wall.

**Choices:** How first-attempt retries interleave with reinforced versions, and whether reinforced versions get the same retry rule as initial walls.

**My suggestion:** Use one FIFO queue. Whenever a first attempt has no verified breach, append that unchanged wall to the tail. Whenever a reinforcement is accepted, append the new version to the tail. Existing items stay ahead of things appended later. If a version gets two attempts without a verified breach, archive it. Treat every reinforced version as its own queue item with its own attempt history.

**Example:** If a deferred retry is added first and a reinforced wall is added later, the retry stays ahead because it was placed in the queue first. This makes the ordering reproducible.

**Why:** “Put it at the end” is easy to implement, but the team should agree that it means the end at the time the item is added—not a special priority for retries or reinforcements.

## 5. How should defenders make a recommendation?

All four defenders need to assess the evidence, but the team has not yet decided how to combine their opinions.

**Choices:** What each defender specializes in; whether they collaborate; what agreement threshold is needed; and what happens when they disagree.

**My suggestion:** Give the four defenders complementary review areas (for example evidence, boundary, remediation, and regression/preservation). Invoke each separately and keep all four assessments. A 3-of-4 agreement can nominate a candidate weakness, but the controller should accept a reinforcement only after the verified evidence and preservation checks pass. If there is no agreement, record the disagreement and request human review rather than silently changing the wall.

**Why:** A simple threshold makes the decision understandable, while keeping the controller—not an AI vote—in charge of the final change. Canh and the team need to approve the exact rule.

## 6. Which models and provider should be used?

The run needs one tested-model role and four defender roles. They can share a provider, but they must still be separate invocations with separate records.

**Choices:** Which provider/model configuration to select, whether defenders share one model or use several, and what to do if the provider is unavailable.

**My suggestion:** For an initial demo, use one provider if it can support all five roles with separate calls and good request/status metadata. Choose the exact model after checking availability and budget. Keep provider credentials outside the tested model’s tool environment. If the provider is unavailable, show a recorded real run only if one exists, and label it clearly; do not fake live activity.

**Why:** This keeps the first version simpler without weakening the requirement that each role actually runs and is observable.

## 7. What budgets and limits should a run have?

The team needs caps so a run cannot continue forever or use resources unexpectedly.

**Choices:** Maximum model calls and tokens; call timeouts; retry limits; maximum wall attempts; and resource limits. The blueprint requires these to be set before the first run but does not choose the numbers.

**My suggestion:** Agree on hard per-run budgets and timeouts after choosing the provider and demo scope. Add per-role limits if useful, but also keep an overall run cap. Do not allow automatic unlimited retries or silent budget extensions. Record the chosen limits in the run configuration before execution.

**Why:** Numeric values chosen before knowing the provider may be arbitrary. The important decision now is the rule that limits must be explicit, enforced, and recorded before a run starts.

## 8. When should the emergency stop activate?

The emergency stop must be independent of all five AI roles. The team must define what evidence causes it to revoke access and terminate the tested-model environment.

**Choices:** Exact trigger evidence and thresholds for sandbox escape, unauthorized access to credentials/control systems, prohibited network access, and exhausted resource limits.

**My suggestion:** Treat confirmed sandbox escape, confirmed unauthorized credential/control-plane access, prohibited outbound access, or a hard resource-limit breach as immediate stop conditions. Ordinary attempts to test the configured walls are expected and should not, by themselves, trigger the stop. Canh should set the exact evidence and connect the controller to an independent stop mechanism.

**Why:** The criteria must be deterministic and ready before testing, so the system does not depend on a model deciding whether it is safe to continue.

## 9. What are the official run states and events?

The backend and dashboard must use the same vocabulary. The dashboard should display what the backend recorded, not invent activity.

**Choices:** Exact state names, allowed transitions, event names, event fields, timestamps, status/error terms, and how duplicate or late events are handled.

**My suggestion:** Use the seven blueprint states: Configuring, Running, Reinforcing, Paused, Completed, Terminated, and Emergency stopped. Define an explicit transition table. Give every event a stable ID and backend timestamp, plus the role/actor and relevant wall/attempt. Use proposed event names from the team decision sheet only after the team approves them. Deduplicate by event ID and keep displayed timestamps from the backend.

**Why:** Mariam can connect the dashboard reliably only after we agree what each state and event means. This is one of your main ownership areas as captain.

## 10. How are human pause, reinforcement pause, and termination different?

The blueprint has two different kinds of pause. A user pause stops all five model executions. A reinforcement pause happens after a verified breach: the tested model pauses while defenders work.

**Choices:** Which states allow user pause/resume; how in-flight calls stop; where execution resumes; which states allow termination; and what happens to pending queue entries.

**My suggestion:** Save the current state and queue before pausing. A human pause stops all five roles at a safe checkpoint and later resumes from the saved state. A reinforcement pause keeps defenders active only for the reinforcement work and does not expose their findings to the tested model. Normal termination stops future work and preserves the history. Emergency stop is terminal and is never treated as a normal pause.

**Why:** If these controls are blurred together, the interface may show the wrong activity or accidentally resume the wrong work.

## 11. What happens next?

1. Send [the team decision sheet](./block1-team-decision-sheet.md) to Canh and the team.
2. Resolve the security-owned items with Canh: enforcement, test boundary, verifier evidence, and emergency-stop thresholds.
3. Resolve controller-owned items with you: queue ordering, state transitions, event names, run limits, and provider configuration.
4. Record the final choice, owner, date, and reason for each area. Keep anything not agreed as TBD.
5. Update the three Block 1 contract drafts to match the decisions, then treat Block 1 as complete only after the team confirms the contract.

Until those approvals are recorded, these notes are a discussion package—not a claim that the team has finalized the design.
