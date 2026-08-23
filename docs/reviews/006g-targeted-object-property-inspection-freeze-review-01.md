# 006G targeted object property inspection - freeze review 01

## Scope and disposition

This is a fresh, independent pre-freeze review of the remediation applied after
runtime fix review 14 and real-GUI attempt 11. The reviewing context did not
implement any of the work under review and had no prior exposure to it. The
reviewer inspected the changed evidence validator and its regressions, the
attempt-11 failure record, the capture-side recording path, the real captured
evidence inventory, contract backward-compatibility claims, and the recorded
final automated gate, and independently re-ran every check reported below.
No repository file was modified by the reviewer.

## Remediation under review

- The strict evidence validator replaced order-sensitive canonical JSON string
  comparisons for public Box capability/properties with order-insensitive
  structural equality, matching the existing native-result checks.
- The post-delete membership expectation was corrected from an exact six-name
  equality (written before real-runtime knowledge) to: unique string list, the
  six remaining fixtures required as a subset, and every other name required to
  match the bounded Body-Origin family pattern
  `^(?:Origin|XY_Plane|XZ_Plane|YZ_Plane|X_Axis|Y_Axis|Z_Axis)\d{0,3}$`.
  A console-mode FreeCAD ground-truth probe reproduced the exact 14-name
  inventory recorded at attempt 11, including `Origin001` as the Origin's
  deduplicated `App::Point` member, proving the evidence truthful and the old
  expectation wrong.
- Regression coverage: key-order irrelevance for native and public Box data;
  acceptance of the exact real 14-name inventory; rejection of a foreign extra
  object, a still-present Cylinder, duplicate fixture names, and an over-long
  origin suffix (`XY_Plane0099`).
- Dependency remediation: locked `pip 26.1.2 -> 26.2.1` above
  `PYSEC-2026-3721`; pip is a transitive dependency of `pip-audit`.

## Findings

1. LOW - `_validate_public_box` did not enforce an exact field set on the
   public Box `data` object, unlike native results. Applied before freeze:
   exact-field-set check added with a negative regression for a leaked extra
   key. Re-verified after application.
2. OBSERVATION - the origin-family regex could theoretically admit fabricated
   extra origin-family-named objects in hand-crafted evidence. Not reachable by
   natural FreeCAD behavior in this deterministic fixture; the capture records
   the live sorted listing, hard-fails on Cylinder presence, and the validator
   independently re-derives absence. Accepted residual risk; subset+regex was
   chosen over exact-multiset pinning for robustness across FreeCAD builds.
3. OBSERVATION - `\d{0,3}` is a tightening upper bound, negative-tested.
4. OBSERVATION - capabilities output envelope advances 0.7 -> 0.8 while input
   stays exactly `{}`; intentional, documented in the versioned contract.
5. OBSERVATION - mixed JSON formatting across cleanup/manifest (controller-
   written) versus the nine Python-captured artifacts is fully explained and
   involves no post-capture re-serialization.

## Independent verification log

- Strict validation of the real attempt-11 artifacts:
  `uv run python scripts/validate_targeted_object_inspection_evidence.py
  --root tests/evidence/targeted-object-inspection` -> PASS, exit 0.
- Focused regressions before the LOW fix: 52 passed. After the LOW fix:
  53 passed.
- Evidence sanitization scan across all 23 artifact files (local paths, memory
  addresses, traceback text, secret-bearing fields): clean; only secret-keyed
  field anywhere is `"token_persisted": false`.
- Backward-compat spot-checks in code and contract: capabilities input remains
  fieldless; four operational tools keep frozen 0.7 schemas; error taxonomy
  uses `STALE_OBJECT_ID`; `STALE_REFERENCE` appears nowhere; canonical bridge
  ceiling 65,536 bytes including newline preserved.
- Full gate re-run on the final state: pytest 794 passed in ~105 s at review
  time (795 after the LOW-fix regression); Ruff PASS; format PASS 123 files;
  Pyright 0 findings; Bandit medium/high 0; pip-audit clean with only the
  documented local-package skip; wheel/sdist double build byte-identical;
  staged add-on trees identical; alpha bundle ZIPs byte-identical.
- Version alignment: pyproduct 0.8.0 equals evidence-pinned cadforge version
  and the planned tag; uv.lock carries pip 26.2.1 and cryptography 50.0.0.

## Final recommendation

```text
READY TO FREEZE 006G
```
