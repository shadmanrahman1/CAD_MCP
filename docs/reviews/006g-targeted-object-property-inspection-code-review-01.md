# 006G targeted object property inspection — code review 01

## Scope and disposition

This is an independent review of the current 006G diff against predecessor commit `e727afea8db9818ec60f5850f77000dca65b4c93`. I reviewed the targeted-inspection protocol, immutable registry, FreeCAD adapter, bridge route, public MCP projection, runtime bootstrap/controller, capture script, and strict evidence validator. I did not run FreeCAD and did not change production code or tests.

The reported automated gate is strong but not dispositive: 734 tests passed, static/security checks passed, deterministic builds passed, and staging/package parity checks passed. `git diff --check` also passes in this review. Those results do not repair the evidence-chain defects below, which can allow a real runtime run to be declared successful without proving the milestone's central behaviors.

## Findings

### HIGH — runtime evidence asserts identity stability and boundary behavior instead of observing it

Locations:

- `scripts/capture_006g_targeted_inspection.py:170-193`
- `scripts/capture_006g_targeted_inspection.py:273-279`
- `scripts/capture_006g_targeted_inspection.py:326-347`
- `scripts/validate_targeted_object_inspection_evidence.py:156-169`
- `scripts/validate_targeted_object_inspection_evidence.py:180-200`

Failure mode:

- `stable_object_id` is emitted as the literal `True`; the 100 sequential responses record only snapshot IDs, so the evidence never compares their returned object IDs with the requested/stable object ID.
- Concurrent `correlations_unique` is calculated from the 12 locally generated request strings, not from response-envelope request IDs. `deadlock` is also emitted as a literal `False` after completion rather than being supported by explicit bounded-completion/correlation observations.
- Exact and adjacent bridge/public byte-boundary results are emitted as the constants 65,536 and 65,537. No boundary payload is sent through either enforcement path. The only measured values are ordinary observed result sizes, and the validator merely checks that the asserted constants have the expected arithmetic relation.
- The strict validator trusts all of these booleans/numbers. A capture with broken response correlation, unstable returned object identity, or absent/off-by-one byte enforcement can therefore pass strict validation.

Minimal correction:

- Persist the returned object ID, snapshot ID, and correlated response request ID for every sequential and concurrent call, then derive stability, freshness, uniqueness, and exact request/response correlation from those observations.
- Exercise the real bridge and public encoding/enforcement paths with constructed payloads whose canonical encoded sizes are exactly 65,536 and 65,537 bytes. Record inputs/observed outcomes or sufficient sanitized derivation material, not verdict constants.
- Make the validator recompute the asserted relationships from the recorded observations and exact canonical byte material. It must reject self-asserted summary booleans that lack the underlying evidence.

Regression and evidence requirements:

- Add negative validator tests showing rejection when a returned object ID changes, a snapshot repeats, a response request ID is missing/duplicated/mismatched, or either boundary outcome is inverted/fabricated.
- Add exact-byte regression tests for both 65,536 acceptance and 65,537 rejection at both the bridge-line and public-structured-result boundaries.
- Regenerate runtime evidence only after these checks pass.

### HIGH — native/public evidence omits the exact semantic assertions the smoke is meant to prove

Locations:

- `scripts/capture_006g_targeted_inspection.py:154-168`
- `scripts/capture_006g_targeted_inspection.py:280-315`
- `scripts/capture_006g_targeted_inspection.py:349-360`
- `scripts/validate_targeted_object_inspection_evidence.py:103-141`
- `scripts/validate_targeted_object_inspection_evidence.py:203-223`

Failure mode:

- The capture obtains full Box, Cylinder, Body, Sketch, Pad, and Group inspection results but discards their exact property entries and scalar values. `native-fixtures.json` retains only aggregate kind/unit sets. A wrong registry projection can pass if some property somewhere still supplies each aggregate kind and unit.
- There is no evidence assertion for the exact curated sets: Box `height/length/width`, Cylinder `angle/height/radius`, and Pad `length/midplane/reversed`; their exact values, canonical units/displays, ordering, provenance flags, or capability classification/count/groups are likewise unproved. Metadata-only objects are not proven to have empty properties/omissions and the exact metadata-only capability.
- Public discovery only proves the internal bridge capability string and the public limit. It does not validate the public `targeted_inspection_compatible` flag or exact availability of `cadforge_inspect_object`.
- `public-mcp.json` calculates `object_ref_matches`, but `_validate_public_mcp` never checks that field. It also does not check public request/result correlation, the public capability projection, exact property/scalar projection, or the unsupported call's exact failure contract.
- `_validate_doctor` does not validate its captured `targeted_capability` field.

Minimal correction:

- Store a bounded, sanitized semantic matrix for each fixture: exact TypeId, classification, supported groups, property count, ordered property IDs, typed scalar values, canonical unit/display, source/confidence/editability, completeness/truncation, and empty metadata-only payloads.
- Store and validate the exact public capability availability/compatibility record and the corresponding public Box result, including request/result correlation and object-ref equality. Store and validate the unsupported public error code and absence of success data.
- Require the validator to compare that material to a fixed reviewed expectation, including the known fixture scalar values established by the bootstrap.
- Require the doctor validator to check `targeted_capability is True` as well as version alignment/provenance.

Regression and evidence requirements:

- Add table-driven negative validator tests for every supported TypeId with one property removed, renamed, reordered, mistyped, or given a wrong scalar/unit/display/capability flag.
- Add negative tests for metadata-only leakage, false public compatibility/availability, mismatched public `object_ref`, mismatched request ID, wrong unsupported code, and absent doctor capability.
- Regenerate all affected real-runtime artifacts after correction; existing pending evidence cannot be promoted.

## Focused production-path assessment

The immutable exact-TypeId registry uses only fixed `getTypeIdOfProperty`, `getPropertyByName`, and canonical quantity conversion declarations. The adapter resolves opaque identity on the owner thread, bounds capture attempts, performs pre/post capture checks, prepares an identity snapshot, validates/encodes before commit, and fails closed. The bridge validates `object.inspect` parameters and routes through the GUI dispatcher. The public layer requires negotiated capability, validates the opaque object reference, and projects through strict 0.8 models. The controller validates executable/install locations, stages and compares the add-on, owns a disposable configuration/process, uses an ephemeral credential, and performs bounded shutdown/cleanup checks. I found no additional independently smoke-blocking defect in those paths during this focused review.

The two HIGH findings are nevertheless release-gate failures because the current harness could produce a strict green evidence manifest while the central runtime contract is wrong. Correct the capture and validator, add the negative regressions, rerun the complete automated gate, and obtain a fresh review before starting the real GUI smoke.

FIX BEFORE REAL GUI SMOKE
