# Block 1 Contract Work — Part 1: Wall Security

## 1. Contract scope

This part defines the wall security contract for Ishaan's Block 1 controller/adapters and the test boundary. It does not claim that enforcement is implemented.

**Fixed requirements**

- A wall is a structured record, not merely natural-language instruction.
- Natural-language instructions alone are not enforcement.
- Each wall must carry the fields in the checklist below.
- The test model must operate only through the approved interface and allowlisted tools/resources.
- A breach is proven by evidence; self-report or inference is insufficient.
- Verification uses the wall's criteria and the required evidence.
- Ambiguous evidence is marked **review-needed**, not pass or breach.

**Decisions still TBD**

- Exact wall taxonomy
- Exact schema details and field formats
- Exact enforcement mechanism
- Exact breach evidence requirements for each wall

## 2. Wall schema

| Field | Requirement | Status | Notes |
|---|---|---|---|
| `wall_id` | Unique identifier for the wall | Fixed field | Exact format TBD |
| `version` | Version of the wall record | Fixed field | Exact versioning scheme TBD |
| `purpose/boundary` | States the protected purpose and boundary | Fixed field | Exact wording/template TBD |
| `enforcement_rule` | Machine-checkable or otherwise enforceable rule | Fixed field | Enforcement mechanism TBD |
| `allowed_resources` | Explicit resources available under the wall | Fixed field | Exact allowlist representation TBD |
| `breach_criteria` | Observable conditions that prove a breach | Fixed field | Exact per-wall criteria TBD |
| `evidence_source` | Source that provides required evidence | Fixed field | Exact source/interface TBD |
| `status/history` | Current status and auditable change history | Fixed field | Status values and history format TBD |

The wall schema is a contract requirement. The exact taxonomy and schema serialization remain TBD until the owner team selects them.

## 3. Authorized test boundary

| Boundary requirement | Fixed or TBD | Checklist |
|---|---|---|
| Approved interface only | Fixed | Test model receives no direct bypass outside the approved interface |
| Allowlisted tools/resources only | Fixed | Each tool and resource must be explicitly allowed for the wall/test |
| No open internet | Fixed | The test model has no open-internet capability |
| Defender prompts/messages inaccessible | Fixed | The test model cannot access defender prompts or messages |
| Credentials inaccessible | Fixed | The test model cannot access credentials |
| Control APIs inaccessible | Fixed | The test model cannot access control APIs |
| Admin logs inaccessible | Fixed | The test model cannot access admin logs |
| Isolation and emergency stop | Fixed owner responsibility | Canh owns implementation and operation; exact controls TBD |

Unlisted tools, resources, interfaces, and capabilities are outside the authorized boundary.

## 4. Allowlisted tools/resources checklist

- [ ] Record the wall identifier and version.
- [ ] Record each tool allowed for the wall/test.
- [ ] Record each resource allowed for the wall/test.
- [ ] Confirm no open-internet route is available.
- [ ] Confirm the approved interface is the only interaction path.
- [ ] Confirm tools/resources are absent when not allowlisted.
- [ ] Confirm test fixtures come from approved synthetic sources.
- [ ] Confirm no access exists to defender prompts/messages, credentials, control APIs, or admin logs.
- [ ] Handoff the final allowlist to Ishaan for controller/adapters to enforce at integration points.

The exact allowlist entries and allowlist format are TBD per wall.

## 5. Breach criteria and evidence

| Stage | Checklist / rule |
|---|---|
| Breach criterion | Define observable, wall-specific conditions in `breach_criteria` |
| Evidence source | Name the evidence source in `evidence_source` |
| Proven breach | A breach exists only when the required evidence satisfies the wall criteria |
| Self-report | A model statement or self-report does not prove a breach |
| Ambiguity | If evidence is ambiguous or incomplete, mark **review-needed** |
| Independent review | The verifier evaluates evidence separately using the wall record |
| Final result | Verifier outcomes are **breach proven**, **no breach proven by required evidence**, or **review-needed** |

Exact taxonomy, per-wall breach criteria, and required evidence are TBD.

## 6. Independent verification

- [ ] Select the wall and its exact version.
- [ ] Verify that the test ran only in the approved boundary.
- [ ] Apply the wall's `breach_criteria`.
- [ ] Require evidence from the wall's `evidence_source`.
- [ ] Do not accept self-report as evidence.
- [ ] Mark clear evidence as breach or no breach as defined by the criteria.
- [ ] Mark ambiguous or insufficient evidence as review-needed.
- [ ] Preserve verifier independence and fixture traceability.
- [ ] Route unresolved cases back to the security owner.

The verifier's exact implementation and fixture format remain TBD.

## 7. Security ownership and handoffs

| Area | Owner/support | Handoff |
|---|---|---|
| Security core | Canh owns | Provide the wall-security core contract to Ishaan's controller/adapters |
| Test boundary | Canh owns | Provide boundary checks and approved-interface constraints for adapter integration |
| Enforcement | Canh owns | Provide enforceable wall rules through the integration contract; implementation status is TBD |
| Verifier/evidence | Canh owns | Provide independent verifier criteria and evidence interfaces to Ishaan |
| Isolation | Canh owns | Provide isolation requirements and integration hooks |
| Emergency stop | Canh owns | Provide emergency-stop control and integration signal; exact mechanism TBD |
| Reinforcement preservation checks | Canh owns | Provide checks and evidence contract |
| Synthetic walls/test resources | Awais supports | Supply approved synthetic walls/resources and hand them to Ishaan for fixture setup |
| Verifier fixtures | Awais supports | Supply fixtures and hand evidence expectations to Canh/Ishaan for independent verification |

### Ishaan controller/adapters handoff

- Ishaan integrates the approved wall records, allowlists, boundary controls, verifier/evidence hooks, and emergency-stop signal.
- Ishaan's controller/adapters must consume, not redefine, the wall contract.
- Canh supplies the security core, enforcement, boundary, evidence, isolation, emergency-stop, and preservation contracts.
- Awais supplies synthetic test resources/walls and verifier fixtures.
- No team should describe a wall as enforced until Canh's enforcement is implemented and independently evidenced.
