# 006G ChatGPT Work Reconciliation

Reconciled on 2026-08-02 against frozen repository commit
`e727afea8db9818ec60f5850f77000dca65b4c93` and annotated tag
`setup-doctor-alpha-v0.7.1`.

## Source boundary

The external tree at `F:\Skill_WORK\CODE\cad-skills-evaluation` is advisory.
It is not imported into this repository and none of its files were edited.
Repository schemas, accepted ADRs, runtime evidence, and frozen tags remain
authoritative when the Work package disagrees with them.

Twenty-one Markdown files were inventoried recursively. No external file is
repository-approved. The Work package's own `COMPLETE` labels describe
authoring status, not OpenCAD Forge implementation or freeze status.

## Work files consulted

| Relative source | Classification | 006G use |
| --- | --- | --- |
| `CADForge_Work_Product_Package_v1.0/CADForge_Work_Product_Package_v1.0/W-01_Master_Product_Plan.md` | CURRENT advisory plan with stale repository inventory | Supplies the broad 006G outcome: curated typed properties, explicit units, object capabilities, stable references, and real-runtime proof. |
| `.../W-04_Targeted_Inspection_Specification.md` | CURRENT advisory specification | Chosen narrow product source for 006G. Its safety rules and typed-presentation goals are accepted after reconciliation. |
| `.../W-02_Public_Read-Only_Alpha_Specification.md` | SUPERSEDED | Assumes a sixth `cadforge_object_summary` tool that does not exist in the frozen repository. Used only to identify migration risk. |
| `.../W-03_Installation_and_Onboarding_Design.md` | DRAFT | Human usability goals are deferred. Its no-token and installer/status-panel assumptions conflict with the authenticated bridge and frozen 006F.1 scope. |
| `.../W-05_Transaction_and_Mutation_Safety_Specification.md` | DRAFT | Confirms mutation belongs to 006I and later. It is a strict 006G non-goal. |
| `.../W-06_CAD_Skills_Integration_Architecture.md` | DRAFT | CAD Skills production integration remains unapproved and out of scope. |
| `.../W-07_Open-Source_Launch_Package.md` and `launch/*` | DRAFT | Public launch, installer, updater, and community work are deferred. |
| `.../W-08_Commercial_and_Open-Core_Strategy.md` | DRAFT | No 006G implementation requirement. |
| `.../W-09_Continuous_Project_Operations.md` | CURRENT process reference with stale status | Supports gate discipline only. Its repository-unavailable and 006E status are superseded. |
| `BENCHMARK_REPORT.md`, `INSTALLATION_REPORT.md`, `THREAT_OBSERVATIONS.md`, `UPSTREAM_PIN.md`, `VIEWER_REPORT.md`, `SOURCES.md`, and operations templates | REFERENCE ONLY | External CAD Skills and viewer evidence is not 006G production input. |

The non-Markdown `registers/open-decisions.csv` was identified as the current
external decision register. Its tool-name, CAD Skills, mutation, and viewer
entries are proposals or open questions; none overrides a frozen repository
decision.

## Accepted requirements

006G accepts these narrow requirements from W-01 and W-04:

- inspect exactly one object selected by its opaque session-scoped object ID;
- expose a small static registry of reviewed typed properties;
- represent physical quantities with an explicit canonical unit;
- report honest per-object curated-property capability;
- preserve read-only behavior and GUI-thread-only FreeCAD access;
- reject stale, deleted, recreated, old-generation, foreign-document, and
  ambiguous object identities;
- reject arbitrary property names, dotted traversal, code, methods, raw
  serialization, and unbounded traversal;
- keep deterministic ordering, bounded values, strict schemas, sanitized
  errors, and real FreeCAD non-mutation evidence;
- preserve existing public read-only behavior with a documented versioned
  migration.

## Repository constraints that override Work

| Work proposal | Repository decision |
| --- | --- |
| Extend `cadforge_object_summary` | That tool does not exist. Add exactly one new tool, `cadforge_inspect_object`, rather than retroactively renaming a frozen tool. |
| Add optional `object_ref` to `cadforge_capabilities` | Frozen 0.7 capabilities input is exactly `{}`. It remains fieldless. Object-specific capability is returned by the targeted inspection result. |
| Caller-selected `detail` or property view | Rejected. The request accepts only `object_ref`; the server chooses the static registry. |
| Placement, geometry, relationships, provenance, hierarchy, and impact in the initial view | Deferred. 006G returns only top-level identity metadata and curated scalar properties. |
| 40/100 properties | The initial registry is capped at 16 entries and every supported type has a smaller exact descriptor set. |
| 128/256 KiB payload and 5/15 second calls | Frozen limits win: one canonical UTF-8 JSON line, including newline, must be at most 65,536 bytes and bridge dispatch remains bounded by 2.0 seconds. |
| Partial property truncation and cursors | Rejected for 006G. The tiny registry is all-or-error; `complete=true`, `truncated=false`, and no cursor. Oversize fails before commit. |
| Generic `STALE_REFERENCE` | Frozen `STALE_OBJECT_ID` is used for valid but noncurrent object IDs. |
| Broad shared value kinds | After independent review, 006G production implements only Boolean and canonical Quantity (`mm`/`deg`) on evidenced native descriptors. Integer, unitless number, enum, bounded string, vector, rotation, reference, reference-list, bounding-box, status, and unavailable variants are deferred. |

The frozen repository also requires reuse of one
`BridgeGenerationStateCoordinator`, the existing document/object observer,
prepared dispatcher completion, top-level domain envelopes, and exact canonical
response encoding. No second identity map, observer, commit path, or envelope
family is permitted.

## Selected product boundary

The selected public workflow is:

```text
cadforge_list_objects
    -> opaque object_ref
cadforge_inspect_object(object_ref)
    -> one bounded typed inspection of that exact current live object
```

The internal method is `object.inspect` with params exactly
`{"object_id":"obj_..."}`. The caller cannot supply a property name, group,
view, FreeCAD Name, Label, index, path, expression, or executable value.

The static first-release registry covers:

- `Part::Box`: Length, Width, Height;
- `Part::Cylinder`: Radius, Height, Angle;
- `PartDesign::Pad`: Length, Midplane, Reversed;
- `PartDesign::Body`, `Sketcher::SketchObject`, and
  `App::DocumentObjectGroup`: metadata-only capability with no property access.

The reviewed production value variants are therefore Boolean and canonical
Quantity (`mm` or `deg`) only. Integer, unitless number, enumeration, and
bounded-string schema machinery may be unit-tested with synthetic fakes, but
006G does not advertise those variants or add fixture-only `CadForge*`
properties to the production registry. They remain deferred until an exact
useful native FreeCAD family is separately evidenced and reviewed.

Unexpected property types and unsafe proxy/container families fail closed. No
generic fallback or `PropertiesList` enumeration exists.

## Compatibility decision

A new public capability justifies product version `0.8.0`. The four unchanged
operational tools (`cadforge_health`, `cadforge_active_document`,
`cadforge_list_objects`, and `cadforge_dependencies`) retain their frozen 0.7
input, data, result, and error schemas. `cadforge_capabilities` retains input
exactly `{}` but advances to a new 0.8 data/result/error schema because its
closed tool inventory changes from five entries to six. The new inspection
tool uses new 0.8 input/data/result/error schemas. This is a documented
capabilities-output compatibility break, not a silent mutation of the 0.7
contract.

Bridge protocol `0.1` and bridge version `0.1.0` remain unchanged. The
handshake gains the additive capability name `targeted_object_inspection`.
That capability is mandatory only for `cadforge_inspect_object`. A same-version
old bridge that lacks it may continue serving the original document tools when
otherwise compatible, but inspection is unavailable without dispatch,
capabilities reports that distinction, public health is degraded through its
existing `package_bridge_alignment` layer, and the existing doctor
`versions.alignment` check is non-healthy. The doctor retains exactly 19 checks.

## Deferred and rejected work

- 006H hierarchy/group views, semantic containment, and dependency impact;
- placement, geometry, topology, Shape, mesh, bounding boxes, volume, and area;
- links and object-reference property values;
- expressions, formula values, arbitrary property lookup, and reflection;
- pagination or caller-selected property subsets;
- human alpha usability-study execution;
- transaction kernel, mutation, recompute, save/open/export;
- CAD Skills, artifact sidecar, viewer sidecar, installer GUI, updater,
  uninstaller, and public launch.

There are no literal W-11 or W-12 files or references in the inventoried Work
tree. The equivalent deferred items are W-04's 006H hierarchy/group view and
006H dependency-impact view. They remain unimplemented.

## Open runtime questions

The plan can proceed without an owner decision, but real FreeCAD validation
must prove:

- exact property type IDs and value shapes for the approved native FreeCAD
  1.1.1 Box, Cylinder, and Pad fixtures;
- safe fixed-name quantity conversion to millimetres and degrees;
- lifecycle callback timing for approved property changes;
- metadata-only behavior for Body, Sketch, and Group;
- exact stale-ID behavior across Name change, delete/recreate, and Stop/Start;
- no mutation, recompute, UI stall, token/path leakage, or reference leak.

If a candidate property cannot satisfy these checks, its descriptor is removed
or the object type fails closed. The adapter never broadens access to make a
fixture pass.

## Final reconciliation status

```text
006G PLAN REVIEW 01 REMEDIATED
FOCUSED INDEPENDENT PLAN REVIEW PENDING
```

Plan Review 01 is preserved at
`docs/reviews/006g-targeted-object-property-inspection-plan-review-01.md`.
Its recommendation was `FIX PLAN BEFORE IMPLEMENTATION`; production remains
unauthorized until a fresh focused reviewer returns exactly
`READY FOR IMPLEMENTATION`.
