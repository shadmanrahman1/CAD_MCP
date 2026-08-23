# 006G Targeted Object Property Inspection Plan Review 01

## Review independence and baseline

This is a fresh planning-only review. The reviewer did not author the 006G
reconciliation, ExecPlan, or ADR and did not edit production code.

Preflight observed branch `feat/006g-targeted-object-property-inspection` at
`e727afea8db9818ec60f5850f77000dca65b4c93`, with annotated predecessor tag
`setup-doctor-alpha-v0.7.1` at HEAD. `git diff --check` passed. The four 006G
planning files and the previously inventoried external-CAD materials remained
untracked; no tracked production change was present.

The review read the four 006G planning files completely; frozen ADR-0003 and
ADR-0004; the 006C-006F.1 milestone, public-contract, doctor, installer, and
packaging records; and the current generation coordinator, identity session,
lifecycle observer, prepared dispatcher, inspection adapters, bridge
server/client, public MCP service/registration, doctor, and bundle builders.
FreeCAD was not launched.

## High findings

### H1 - The proposed strict public input type rejects the documented wire string

- **Severity:** High
- **Exact file/section:**
  `docs/execplans/issue-006g-targeted-object-property-inspection.md`,
  `Selected public MCP tool` and `Public MCP integration`.
- **Concrete failure mode:** The plan specifies
  `InspectObjectInput(object_ref: ObjectSessionId)` inside the current strict
  Pydantic public-contract architecture. `ObjectSessionId` is a frozen stdlib
  dataclass whose own `model_validate()` accepts a string, but strict Pydantic
  model validation does not call that method for a wire string; it expects an
  existing dataclass instance or object-shaped dataclass input. A direct probe
  against the frozen code rejected
  `{"object_ref":"obj_AAAAAAAAAAAAAAAAAAAAAA"}`. Implemented literally, the
  documented valid MCP request fails, and discovery can advertise the wrong
  object-shaped schema instead of one exact string field.
- **Minimal required correction:** Specify a strict public string field with
  the exact frozen `obj_` grammar in its generated JSON schema, followed by an
  explicit one-way conversion to `ObjectSessionId` after public validation.
  Do not expose a dataclass-shaped public input and do not relax strict unknown
  field or type rejection.
- **Regression/evidence requirement:** Prove discovery reports exactly one
  required string property and no additional properties; the canonical string
  succeeds; missing, null, object, array, integer, whitespace, bad prefix,
  wrong length, bad alphabet, and extra-field requests fail before bridge
  construction; and only the converted `ObjectSessionId` reaches the typed
  bridge client.

### H2 - Test-only `CadForge*` properties are being promoted into production scope

- **Severity:** High
- **Exact file/section:**
  `docs/project-control/006g-work-reconciliation.md`, `Selected product
  boundary`; `docs/execplans/issue-006g-targeted-object-property-inspection.md`,
  `Typed property registry`, `Fake-FreeCAD test plan`, and `Real FreeCAD smoke
  plan`; `docs/adr/ADR-0007-targeted-object-property-inspection.md`, `Static
  registry`.
- **Concrete failure mode:** Seven production descriptors exist only on a
  generic `App::Feature` after someone fabricates custom properties named
  `CadForgeBoolean`, `CadForgeInteger`, `CadForgeNumber`, `CadForgeLength`,
  `CadForgeAngle`, `CadForgeEnumeration`, and `CadForgeText`. They are called a
  fixture family in the plan and are the only planned production coverage for
  integer, unitless number, enum, and string. This turns test scaffolding into a
  public product allowlist, provides no inspected fact for ordinary FreeCAD
  objects, and conflicts with the runtime rule not to fabricate a fixture only
  to obtain a desired property type.
- **Minimal required correction:** Remove fixture-only names from the
  production registry. Replace them only with exact properties on genuine,
  representative native object families that can be reproducibly observed in
  the pinned runtime. If such a family is not available, narrow the approved
  006G value families honestly rather than manufacturing coverage. Synthetic
  properties may remain in unit fakes solely to test generic schema machinery,
  not to claim production support or real-runtime coverage.
- **Regression/evidence requirement:** For every retained production
  descriptor, record a reproducible native FreeCAD fixture, exact object
  `TypeId`, property name/type, and observed value shape. Add a registry guard
  rejecting fixture-only `CadForge*` sources and a runtime evidence check that
  fixture construction did not add a property merely to satisfy the matrix.

### H3 - The property registry and discriminated value contracts are not exact enough to implement

- **Severity:** High
- **Exact file/section:**
  `docs/execplans/issue-006g-targeted-object-property-inspection.md`,
  `Result-schema decision`, `Typed property registry`, `Property categories`,
  `Unit handling`, `Ordering`, `Bounds`, and `Sanitization`;
  `docs/adr/ADR-0007-targeted-object-property-inspection.md`, `Decision` and
  `Static registry`.
- **Concrete failure mode:** The plan names six value kinds but defines only a
  quantity wire example. It does not freeze the exact fields and invariants for
  boolean, integer, number, enum, and string variants. Descriptors also lack
  the required exact read operation, nullability, concrete numeric magnitude,
  per-value encoded-byte bound, sanitizer, and future writability
  classification. Enum behavior omits the exact accepted container type,
  selected-value membership rule, empty-domain rule, and failure precedence.
  Numeric behavior omits boolean rejection and negative-zero normalization;
  quantity display formatting is described as server-generated without an
  exact deterministic algorithm. Different implementations could therefore
  produce incompatible canonical bytes, accept type-confused values, or call
  different FreeCAD APIs while each claiming plan compliance.
- **Minimal required correction:** Add closed schemas for every discriminated
  value variant and an exact descriptor table. For each descriptor freeze the
  property-type probe, value read, optional enum-domain read, accepted concrete
  return shapes, nullability, numeric/character/encoded-byte bounds,
  canonicalization and display rules, sanitizer, absence/error behavior,
  ordering key, and `inspectable_only` future-write classification. State that
  every property API argument is a descriptor constant and that no fallback
  serializer or accessor exists.
- **Regression/evidence requirement:** Add schema round trips and negative
  tests for every field and unknown field; booleans masquerading as integers;
  signed boundaries; magnitude, NaN, infinity, and negative zero; exact
  `mm`/`deg` conversion and display bytes; enum empty/duplicate/oversized/
  invalid-selected/custom-container cases; empty, Unicode, unsafe,
  path-like, secret-like, and oversized strings; runtime property-type
  mismatch; and proof of exact API call names/counts from descriptor constants.

### H4 - The public 0.7/0.8 migration contains a direct capabilities-schema contradiction

- **Severity:** High
- **Exact file/section:**
  `docs/project-control/006g-work-reconciliation.md`, `Compatibility decision`;
  `docs/execplans/issue-006g-targeted-object-property-inspection.md`, `Public
  MCP integration`, `Acceptance criteria`, and decision-log entry `Advance
  product/discovery/new result to 0.8`; `docs/adr/ADR-0007-targeted-object-property-inspection.md`,
  `Envelopes and compatibility`.
- **Concrete failure mode:** The reconciliation says all five existing input
  and data schemas remain unchanged, while the same paragraph requires
  `cadforge_capabilities` to report six tools under
  `cadforge-read-only/0.8`. The frozen `CapabilitiesData` permits exactly five
  entries and its tool-name literal excludes the new tool, so its data schema
  cannot remain unchanged. The plan also says there is one new 0.8 result model
  for inspection but never states whether capabilities uses
  `cadforge.tool-result/0.7` or `/0.8`, nor which public error schema the two
  changed tools use. An implementer must guess how to split the current single
  `PublicToolResultBase`, risking silent mutation of all five responses or an
  internally invalid capabilities result.
- **Minimal required correction:** Publish an exact per-tool version table.
  Preserve the four unchanged operational tools at their frozen 0.7
  input/data/result contracts; preserve capabilities input exactly `{}` but
  explicitly define its new 0.8 data and result schema; define the new inspect
  input/data/result/error schema; and state the precise compatibility break for
  consumers that validate the old exact five-entry capabilities payload.
  Remove the claim that the old capabilities data schema is unchanged.
- **Regression/evidence requirement:** Keep byte-for-byte canonical 0.7
  fixtures for health, active document, list objects, and dependencies. Add
  exact 0.8 success/error fixtures for capabilities and inspection, closed
  JSON-schema snapshots, cross-version rejection tests, and a test proving the
  fieldless capabilities input remains unchanged while its versioned output
  contains the sixth tool exactly once.

### H5 - Same-version old bridges are not explicitly excluded from targeted inspection or doctor health

- **Severity:** High
- **Exact file/section:**
  `docs/execplans/issue-006g-targeted-object-property-inspection.md`, `Public
  MCP integration`, `Doctor and bundle updates`, `Public MCP client-test plan`,
  and `Risks and alternatives`; `docs/adr/ADR-0007-targeted-object-property-inspection.md`,
  `Envelopes and compatibility`.
- **Concrete failure mode:** The plan deliberately keeps bridge version 0.1.0
  and protocol 0.1, so `targeted_object_inspection` in the handshake is the only
  runtime discriminator between the frozen add-on and the new one. The plan
  does not explicitly require inspect preflight, per-tool capabilities
  availability, health/alignment, or one of the existing 19 doctor checks to
  require that capability. A 0.8 MCP process can therefore see an old running
  0.1.0 bridge as version-compatible, advertise inspection as available, call
  an unknown method, or let doctor report healthy when disk contents are new
  but the running process is old.
- **Minimal required correction:** Make the handshake capability a mandatory
  precondition for only `cadforge_inspect_object`, while `document_read`
  continues to govern the frozen document tools. Define six-entry availability
  in the mixed runtime case, update health/alignment semantics, and assign the
  handshake-capability check to an existing doctor check without changing the
  frozen 19-check count or doctor side-effect policy.
- **Regression/evidence requirement:** Test new MCP/new bridge, new MCP/old
  same-version bridge, missing capability, duplicate/malformed capability,
  new files with an old running process, bridge stopped, and Stop/Start. The
  old bridge must leave the original five tools usable where otherwise
  compatible, mark inspection unavailable without dispatch, and cause doctor
  to report the precise non-healthy alignment state with all 19 checks in
  frozen order.

## Medium findings

### M1 - Byte-ceiling semantics and evidence are conflated across bridge and MCP layers

- **Severity:** Medium
- **Exact file/section:**
  `docs/execplans/issue-006g-targeted-object-property-inspection.md`,
  `Truncation`, `Exact byte enforcement`, `Public MCP integration`, `Real
  FreeCAD smoke plan`, and `Risks and alternatives`; frozen
  `docs/contracts/006f-public-contract.md`, `Result ceiling`.
- **Concrete failure mode:** The internal bridge has a canonical JSON-line
  limit including its newline. The frozen public MCP contract instead states a
  JSON-byte result ceiling and the current public enforcement serializes the
  structured result without a newline. The plan calls both “the same” ceiling
  without defining the canonical measured object for the new 0.8 layer. It
  also requires all-or-error inspection with at most seven concrete
  descriptors per currently listed type, yet promises adjacent 65,536/65,537
  targeted results and largest-prefix evidence. Under the declared value
  bounds, there may be no valid targeted result near that boundary and there
  is intentionally no property prefix to select. Evidence could therefore
  test an unrelated padded envelope or silently change frozen public sizing
  while claiming targeted coverage.
- **Minimal required correction:** Define separately: exact internal
  `InspectionResultEnvelope` line bytes including newline; exact public 0.8
  structured-content canonical bytes and whether a newline participates; and
  the writer parity check. Compute the maximum legal targeted result from the
  final registry. If it is always below the ceiling, require a proof of that
  bound plus the shared encoder's exact 65,536/65,537 regression, and remove
  claims of a near-boundary real targeted fixture. If a legal targeted result
  can exceed the bound, define the exact all-or-error candidate pair; do not
  introduce unplanned truncation merely to manufacture a prefix.
- **Regression/evidence requirement:** Check exact canonical bytes with
  escaped BMP/non-BMP text and maximum request ID; writer parity; one send for
  65,536 and zero sends for 65,537; public-size behavior under the explicitly
  versioned rule; maximum-registry result size; no snapshot commit on oversize;
  and honest evidence classification when a targeted near-boundary result is
  impossible.

## 28-criterion disposition

| # | Criterion | Disposition |
| ---: | --- | --- |
| 1 | Product scope | Needs H2; the overall one-object read-only boundary is otherwise sound. |
| 2 | Public MCP naming | Pass: `cadforge_inspect_object` is narrow and does not rename a frozen tool. |
| 3 | Exact request schema | Needs H1. |
| 4 | Arbitrary-property escape paths | Pass subject to H3's exact constant-only access contract. |
| 5 | Opaque object identity | Pass: only frozen `obj_` identity is accepted. |
| 6 | Stale/deleted/recreated behavior | Pass: no Name/Label/index fallback and frozen invalidation are required. |
| 7 | Lifecycle revision safety | Pass: one coordinator, callback revision, final state-reference checks, and conflict handling are retained. |
| 8 | Static property registry | Needs H2 and H3. |
| 9 | Supported FreeCAD property types | Needs H2 and H3 plus pinned-runtime confirmation. |
| 10 | Quantity/unit semantics | Needs H3. |
| 11 | Enum semantics | Needs H3. |
| 12 | Bounded-string handling | Needs H3. |
| 13 | Unsupported/unsafe behavior | Pass: absence is narrow and other failures are fail-closed, subject to exact H3 rules. |
| 14 | Deterministic ordering | Pass: properties, omissions, and groups have fixed order; enum domain order is intentionally preserved. |
| 15 | Response truncation | Pass for the selected complete-or-error contract, with M1 evidence wording corrected. |
| 16 | Exact 65,536-byte enforcement | Needs M1. |
| 17 | Two-attempt capture consistency | Pass: at most two attempts, scalar/property comparison, and final revalidation are specified. |
| 18 | Prepared completion | Pass: the frozen dispatcher completion lock and coordinator commit remain the sole publication path. |
| 19 | Timeout/Stop behavior | Pass: timeout, Stop, abandonment, and old generation discard without commit. |
| 20 | Error-envelope compatibility | Needs H4's exact public version/error table; internal domain/infrastructure separation is correct. |
| 21 | Public MCP backward compatibility | Needs H4 and H5. |
| 22 | Doctor/tool-count implications | Needs H5; retain exactly 19 ordered checks. |
| 23 | Package/version implications | Pass: repository convention supports product 0.8.0 while bridge/protocol stay capability-negotiated. |
| 24 | Alpha bundle implications | Pass subject to H5/M1 alignment and evidence; deterministic staged/bundle parity is planned. |
| 25 | Security | Pass subject to H3: authentication, closed allowlists, sanitation, and no dynamic execution are retained. |
| 26 | Non-mutation | Pass: no setters, recompute, transaction, selection, visibility, file, or process operation is authorized. |
| 27 | Real FreeCAD smoke feasibility | Needs H2 and M1; the remaining fixture, stress, lifecycle, unit, and cleanup matrix is feasible. |
| 28 | Scope leakage into 006H or mutation | Pass: hierarchy, semantic relationships, geometry, placement, CAD Skills, and mutation remain deferred. |

## Positive observations

- Reusing the frozen generation coordinator, observer, opaque IDs, and
  prepared completion is the correct architecture; no competing identity or
  lifecycle truth is proposed.
- The two-attempt GUI-thread capture, final revalidation, exact active-document
  membership, Name invalidation, Label stability, delete/recreate rotation,
  and Stop/Start isolation match the frozen 006D/006E behavior.
- Property selectors, paths, wildcards, expressions, generic serialization,
  Shape, placement, geometry, links, hierarchy, recompute, and mutation are
  excluded explicitly.
- Domain inspection outcomes remain top-level
  `InspectionResultEnvelope`; authentication, request, dispatcher, timeout,
  and shutdown outcomes remain in the generic envelope.
- The implementation, automated verification, independent code review, real
  FreeCAD smoke, strict evidence, runtime review, provenance, commit, and tag
  gates are appropriately ordered.

## Required planning remediation

1. Correct the strict public `object_ref` representation and discovery schema.
2. Remove fixture-only `CadForge*` properties from production support or
   replace them with evidenced native descriptors and narrow value families.
3. Freeze exact descriptor reads, value schemas, bounds, nullability,
   canonicalization, enum membership, units, and sanitization.
4. Replace the contradictory capabilities compatibility claim with an exact
   per-tool 0.7/0.8 input/data/result/error version table.
5. Make `targeted_object_inspection` an explicit per-tool public, health, and
   existing-doctor-check runtime gate while preserving all 19 checks.
6. Separate bridge-line and MCP structured-result byte rules and make
   boundary evidence achievable and honest under all-or-error semantics.

The plan is directionally strong, but these corrections are contract decisions
and cannot safely be delegated to production implementation.

FIX PLAN BEFORE IMPLEMENTATION
