# Issue 006G Implementation And Smoke Readiness

## Current gate

```text
READY FOR IMPLEMENTATION
```

Independent Plan Review 01 required remediation. Independent Plan Review 02
verified every correction and approved implementation. Production work begins
from predecessor commit `e727afea8db9818ec60f5850f77000dca65b4c93` on branch
`feat/006g-targeted-object-property-inspection`.

## Approved boundary

- public tool `cadforge_inspect_object`;
- input exactly one strict opaque `object_ref` string;
- internal method `object.inspect` with exactly one typed `object_id`;
- native Box, Cylinder, and Pad Boolean/Quantity descriptors only;
- Body, Sketch, and Group metadata-only;
- one frozen identity/generation/observer/prepared-completion architecture;
- complete-or-error result under exact bridge/public byte ceilings;
- no arbitrary properties, Shape, geometry, placement, hierarchy, links,
  recompute, mutation, files, shell, Python, or CAD Skills integration.

## Work packages

| Package | Status | Verification |
| --- | --- | --- |
| 006G-A request protocol | complete | strict schema and bridge-validation tests |
| 006G-B typed result protocol | complete | Boolean/Quantity schema, canonical, and negative tests |
| 006G-C static registry | complete | immutable exact native descriptor tests |
| 006G-D identity resolver | complete | stale/lifecycle/no-fallback tests |
| 006G-E bounded GUI adapter | complete | fake-FreeCAD/race/non-mutation tests |
| 006G-F prepared completion | complete | timeout/Stop/conflict/cleanup tests |
| 006G-G bridge routing | complete | authenticated method and exact parameter tests |
| 006G-H public MCP tool | complete | exact discovery/call/error tests |
| 006G-I compatibility | complete | 0.7/0.8 and old-bridge capability tests |
| 006G-J doctor alignment | complete | unchanged 19-check contract tests |
| 006G-K packaging | complete | staged/wheel/sdist/bundle deterministic parity tests |
| 006G-L evidence | complete | pending/strict validator tests and autonomous harness |
| 006G-M documentation | complete | contract/runbook/release/install/troubleshooting set |
| 006G-N complete verification | complete | final post-remediation repository gates and freeze review |

## Gate history

| Gate | Result |
| --- | --- |
| Fresh predecessor Ruff | PASS |
| Fresh predecessor format | PASS, 111 files |
| Fresh predecessor Pyright | PASS, zero findings |
| Fresh predecessor pytest | PASS, 689 tests in 162.43 seconds; one cache-permission warning preserved |
| Independent Plan Review 01 | `FIX PLAN BEFORE IMPLEMENTATION` |
| Independent Plan Review 02 | `READY FOR IMPLEMENTATION` |
| First implementation pytest | PASS, 733 tests in 99.31 seconds; one cache-permission warning preserved |
| First implementation Bandit | PASS, no medium/high findings |
| First implementation pip-audit | FAIL, `cryptography 49.0.0` / `PYSEC-2026-3552` |
| Dependency remediation | `cryptography 50.0.0`; pip-audit PASS with only the documented local-package skip |
| Deterministic build gate | PASS, two add-ons, wheel/sdist sets, and alpha bundles matched |
| Independent Code Review 01 | `FIX BEFORE REAL GUI SMOKE`; two HIGH evidence-chain findings |
| Code Review 01 remediation | raw identity/correlation/latency observations, production boundary probes, exact native/public semantic matrix, doctor capability, and negative validator regressions |
| Independent Code Review 02 | prior HIGH findings resolved; `FIX BEFORE REAL GUI SMOKE` for runtime field typo and latency-summary derivation |
| Code Review 02 remediation | corrected `total_object_count`, connected-status narrowing, persisted-observation latency summary, regression, and Pyright coverage for `scripts/` |
| Independent Code Review 03 | `READY FOR REAL GUI SMOKE`; all prior findings resolved |
| Real GUI attempts 1-8 | failed closed during fixture/lifecycle/public stages; each failure produced a sanitized record and reviewed bounded remediation |
| Real GUI attempts 9-10 | failed on an exact-proxy post-delete `changed` callback; runtime diagnostic reviews 11/13 and runtime fix reviews 08-12/14 remediated lifecycle tracking without weakening fail-closed behavior |
| Runtime fix review 14 | `READY FOR REAL GUI SMOKE`; anti-resurrection review found no blocking finding |
| Real GUI attempt 11 | full runtime capture PASS: native fixture matrix, 100 sequential calls, 12 bounded concurrent calls, byte boundary probes, public MCP calls, doctor observation, non-mutation comparison, identity lifecycle including delete/recreate ID rotation and Stop/Start session rotation, cleanup with installed parity |
| Attempt 11 strict evidence validation | FAIL, `json_object_key_order_misclassified`: order-sensitive canonical JSON comparisons misclassified semantically equal objects |
| Evidence remediation part 1 | validator compares structures with order-insensitive equality; regression covers reversed key order for native and public Box capability/properties |
| Attempt 11 re-validation | FAIL, `post-delete membership is invalid`: real FreeCAD lists the Body Origin family (`Origin`, its `App::Point` stored as `Origin001`, planes, axes) which the exact six-name expectation predated |
| FreeCAD ground-truth probe | console-mode scratch document reproduced the exact 14-name post-delete inventory of attempt 11, proving the evidence truthful and the expectation wrong |
| Evidence remediation part 2 | post-delete membership requires the six remaining fixtures as a subset, rejects duplicates and any non-fixture name outside the bounded Body-Origin family pattern; four negative regressions added |
| Strict evidence validation (attempt 11 artifacts) | PASS |
| Dependency remediation | locked `pip 26.1.2 -> 26.2.1` above `PYSEC-2026-3721`; pip-audit PASS with only the documented local-package skip |

## Final automated gate on this state

| Check | Result |
| --- | --- |
| `git diff --check` | PASS |
| `uv run ruff check .` | PASS |
| `uv run ruff format --check .` | PASS, 123 files |
| `uv run pyright` | PASS, 0 errors/warnings |
| `uv run pytest -q` | PASS, 794 tests in 105.61 s; one documented cache-permission warning |
| `uv run bandit -r apps packages scripts -q -ll` | PASS, 0 medium/high findings |
| `uv run pip-audit` | PASS, no known vulnerabilities; local `opencad-forge` skip only |
| Deterministic wheel/sdist double build | byte-identical SHA-256 |
| Deterministic staged add-on double build | identical tree hashes |
| Deterministic alpha bundle double build | identical ZIP SHA-256 |
| Independent freeze review (fresh context) | one LOW strictness suggestion applied with regression; `READY TO FREEZE 006G` |

## Next gate

All gates satisfied. Freeze executed as commit
`feat(inspect): add targeted typed object inspection` with annotated tag
`targeted-object-inspection-v0.8.0`; final release artifacts are rebuilt from
the clean tagged tree. No push is authorized.
