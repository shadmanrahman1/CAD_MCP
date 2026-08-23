# 006G Targeted Object Property Inspection Plan Review 02

## Review independence and scope

This is a fresh focused planning-only review. The reviewer did not author Plan
Review 01 or its remediation, did not edit the reconciliation, ExecPlan, ADR,
status record, or production code, and reviewed the remediated package as a new
implementation gate.

The review read Plan Review 01 and all four remediated 006G planning files in
full. It also inspected the frozen 006F public contract and implementation,
handshake validation, bridge client/server registration, identity and
generation state, prepared dispatcher completion, ADR-0003, ADR-0004, and the
006F.1 doctor alignment path. FreeCAD was not launched; the planned pinned
FreeCAD observations remain implementation/runtime evidence requirements, not
facts claimed by this planning review.

Preflight observed branch `feat/006g-targeted-object-property-inspection` at
`e727afea8db9818ec60f5850f77000dca65b4c93`, with annotated predecessor tag
`setup-doctor-alpha-v0.7.1` at HEAD. `git diff --check` passed. There were no
tracked or staged changes. The intentional 006G planning files and previously
identified external-CAD planning materials remained untracked.

## Review 01 remediation verification

| Finding | Resolution verification | Disposition |
| --- | --- | --- |
| H1 - public input rejected the wire string | The ExecPlan `Selected public MCP tool`, `Request contract`, and `Public MCP integration`, ADR `Decision`, and reconciliation `Selected product boundary` now require an exact strict string with pattern `^obj_[A-Za-z0-9_-]{22}$`, length 26, one required field, no additional properties, and a one-way post-validation conversion to `ObjectSessionId`. The negative discovery/request matrix proves wrong shapes and malformed strings fail before bridge construction. | Resolved |
| H2 - fixture-only properties entered production scope | The reconciliation `Selected product boundary`, ExecPlan `Typed property registry`, and ADR `Static registry` remove every `CadForge*` descriptor from production. The registry guard prohibits that prefix, production coverage is limited to native Box, Cylinder, and Pad descriptors, and runtime evidence must confirm each exact native property without adding fixture properties. | Resolved |
| H3 - registry and value contracts were under-specified | The ExecPlan `Result-schema decision`, `Typed property registry`, `Property categories`, `Unit handling`, `Bounds`, `Ordering`, and `Sanitization` now close production values to Boolean and Quantity only. They freeze exact APIs, accepted built-in scalar shapes, null rejection, finite/range checks, negative-zero normalization, units, display formatting, encoded bounds, failure behavior, descriptor-constant-only arguments, ordering, and `inspectable_only`. Enum, string, integer, and unitless-number production contracts are explicitly deferred, so their former ambiguity is not an implementation choice. | Resolved |
| H4 - capabilities migration contradicted its frozen schema | The reconciliation `Compatibility decision`, ExecPlan `Public MCP integration`, and ADR `Envelopes and compatibility` now contain an exact per-tool split. Health, active document, object listing, and dependencies keep their complete 0.7 contracts; capabilities keeps input `{}` but moves its changed data/result/error to 0.8; inspection is wholly new 0.8. The capabilities-output break and cross-version tests are explicit. | Resolved |
| H5 - old same-version bridges could be mistaken for aligned 0.8 runtimes | The same compatibility sections make `targeted_object_inspection` a mandatory preflight only for the new tool. Absence prevents inspection dispatch, retains otherwise compatible legacy tools, changes six-tool availability honestly, degrades the existing health alignment layer, and makes the existing doctor `versions.alignment` check non-healthy without changing the 19-check count. Missing, duplicate, malformed, old-process, stopped, and restart cases are in the test/runtime matrix. | Resolved |
| M1 - bridge and public byte ceilings were conflated | The ExecPlan `Exact byte enforcement` and ADR `Bounds and encoding` separately define the internal aliased `InspectionResultEnvelope` line including one newline and the public aliased structured-result object without a newline. Both remain capped at 65,536 bytes. The plan requires a computed maximum legal targeted result plus the shared writer's exact 65,536/65,537 proof when the small native registry cannot approach the limit; no padded fixture or artificial truncation is permitted. | Resolved |

All six corrections are consistent across the reconciliation, ExecPlan, ADR,
and status record. The narrowing to native Boolean and Quantity values does not
leave a requirement to implement dormant enum, string, integer, or unitless
number variants in the production protocol.

## Findings

No High, Medium, or Low planning finding remains. In particular, the frozen
strict handshake still supplies an appropriate typed capability boundary; the
plan explicitly assigns any required duplicate-capability hardening and
mixed-runtime behavior to protocol, public-service, doctor, and regression
work rather than allowing dispatch to guess. The exact runtime property shapes
remain fail-closed smoke gates, so uncertainty about a candidate native
descriptor cannot broaden the registry or become an unsupported success.

## 28-criterion disposition

| # | Criterion | Disposition |
| ---: | --- | --- |
| 1 | Product scope | Pass. One current object, curated scalar facts, read-only behavior, and no 006H or mutation scope. |
| 2 | Public MCP naming | Pass. `cadforge_inspect_object` is one additive narrow tool and no frozen name changes. |
| 3 | Exact request schema | Pass. One required strict 26-character `object_ref` string, closed schema, explicit typed conversion. |
| 4 | Arbitrary-property escape paths | Pass. No caller property selector, dynamic accessor, `PropertiesList`, fallback serializer, or caller value reaches a property API. |
| 5 | Opaque object identity | Pass. Only frozen `obj_` session identity is accepted; Name, Label, index, path, hash, repr, and Python identity are excluded. |
| 6 | Stale/deleted/recreated behavior | Pass. Current membership is proven; Name invalidation, delete/recreate, close, foreign/unknown ID, old generation, and ambiguity fail stale without retargeting. |
| 7 | Lifecycle revision safety | Pass. One frozen coordinator/observer, exact base-state reference, revision equality, callback-backed invalidation, and final revalidation are retained. |
| 8 | Static property registry | Pass. Immutable exact TypeId/descriptor tuples, at most 16, constant-only API arguments, and `CadForge*` production guard. |
| 9 | Supported FreeCAD property types | Pass. Production support is honestly narrowed to exact native `App::PropertyBool`, `App::PropertyLength`, and `App::PropertyAngle`; pinned-runtime proof may only narrow it further. |
| 10 | Quantity/unit semantics | Pass. Fixed `mm`/`deg` conversion, exact scalar shape, finite closed ranges, float normalization, negative-zero handling, and deterministic `.15g` display. |
| 11 | Enum semantics | Pass by explicit deferral. No enumeration variant is advertised, emitted, or available through a fallback. |
| 12 | Bounded-string handling | Pass by explicit property-value deferral; only bounded/sanitized frozen identity metadata and fixed ASCII quantity display strings remain. |
| 13 | Unsupported/unsafe behavior | Pass. Unknown families, unexpected proxy/container shapes, missing required properties, type/value/range/conversion failures, and unsafe values fail closed with stable errors. |
| 14 | Deterministic ordering | Pass. Property and omission IDs sort ascending, groups sort lexically, descriptors are unique, and model field order is fixed. |
| 15 | Response truncation | Pass. Inspection is complete-or-error with `complete=true`, `truncated=false`, no cursor, and no partial property result. |
| 16 | Exact 65,536-byte enforcement | Pass. Bridge newline-inclusive and public newline-free measured objects are separate, canonical, independently bounded, and covered by exact shared-writer boundary evidence. |
| 17 | Two-attempt capture consistency | Pass. Each attempt performs two observations plus final revalidation; only the first instability retries and the second fails with a sanitized stable outcome. |
| 18 | Prepared completion | Pass. Existing `PreparedDispatchResult`, completion lock, coordinator reference/revision check, and sole `commit_prepared` route remain authoritative. |
| 19 | Timeout/Stop behavior | Pass. Timeout, Stop, abandonment, late result, stale generation, and restart discard without commit or cross-generation publication. |
| 20 | Error-envelope compatibility | Pass. Domain outcomes stay top-level `InspectionResultEnvelope`; generic auth/request/dispatch/timeout/shutdown outcomes stay unchanged `ResponseEnvelope`; public 0.7/0.8 errors are per-tool versioned. |
| 21 | Public MCP backward compatibility | Pass. Four unchanged operational tools retain complete 0.7 contracts; the capabilities output break is explicit; the sixth tool and its availability are 0.8. |
| 22 | Doctor/tool-count implications | Pass. Expected inventory becomes six while the doctor retains exactly 19 ordered diagnostic-only checks and uses existing `versions.alignment` for the new capability. |
| 23 | Package/version implications | Pass. Product/import distribution move to 0.8.0; bridge 0.1.0 and protocol 0.1 remain additive and capability-negotiated. |
| 24 | Alpha bundle implications | Pass. The 0.8 staged add-on, wheel/sdist, bundle schema, allowlists, deterministic rebuilds, parity, manifest, and provenance gates are identified. |
| 25 | Security | Pass. Authenticated loopback, strict schemas, static method/property allowlists, fixed sanitation, bounded work, and no dynamic execution/files/network surface are preserved. |
| 26 | Non-mutation | Pass. No setter, recompute, transaction, selection/visibility change, save/open/export, or CAD mutation is authorized; before/after evidence is required. |
| 27 | Real FreeCAD smoke feasibility | Pass. Native Box/Cylinder/Pad plus metadata-only and unsupported fixtures, lifecycle races, stress, units, computed maximum, shared byte boundary, old bridge, doctor, non-mutation, and cleanup are executable gates. A descriptor that fails pinned-runtime proof is removed or the type fails closed. |
| 28 | Scope leakage into 006H or mutation | Pass. Placement, geometry, topology, hierarchy, semantic relationships, impact, links, CAD Skills, and all mutation remain explicitly deferred. |

## Gate conclusion

The remediated plan is exact enough to implement without an unsafe product or
contract choice being delegated to production code. Runtime-dependent native
binding facts are bounded by explicit fail-closed tests and the mandatory real
FreeCAD evidence/review sequence. Implementation remains responsible for
meeting every automated, code-review, staged, runtime, evidence, and freeze
gate; this recommendation approves the plan only.

READY FOR IMPLEMENTATION
