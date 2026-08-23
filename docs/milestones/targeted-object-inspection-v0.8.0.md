# Targeted Object Inspection v0.8.0

Milestone 006G adds `cadforge_inspect_object`, a sixth bounded read-only MCP tool,
and the additive internal bridge method `object.inspect`. It inspects one exact
current live FreeCAD object by its lifecycle-safe opaque identity and returns
typed, server-approved property information from an immutable native registry.

## Implemented

- Strict public input: exactly one opaque `object_ref`; no caller-selected
  properties, selectors, paths, or reflection of any kind.
- Internal `object.inspect` with exactly one typed `object_id` parameter over
  authenticated bridge protocol 0.1 (bridge version 0.1.0 unchanged).
- Server-owned static typed property registry capped at 16 entries. Production
  value families are Boolean and canonical Quantity (`mm`, `deg`) on evidenced
  native descriptors: `Part::Box` length/width/height, `Part::Cylinder`
  radius/height/angle, `PartDesign::Pad` length/midplane/reversed.
  `PartDesign::Body`, `Sketcher::SketchObject`, and `App::DocumentObjectGroup`
  are metadata-only with zero property access.
- Reuse of the single frozen identity architecture: one
  `BridgeGenerationStateCoordinator`, one document/object observer, prepared
  dispatcher completion, at most two GUI-thread capture attempts, exact
  fail-closed resolution, and no second identity map or commit path.
- Lifecycle guarantees proven at runtime: Label change preserves identity;
  delete/recreate rotates identity; old IDs fail `STALE_OBJECT_ID`; Stop/Start
  rotates the identity session; foreign and unknown IDs fail closed; stale
  objects are never resolved by Name, Label, position, or Python identity.
- Deterministic complete-or-error results under the frozen 65,536-byte
  canonical response ceiling including newline, with deterministic ordering
  (`property_id_ascending`) and no partial serialization.
- Compatibility: four operational tools keep their frozen 0.7 schemas;
  `cadforge_capabilities` keeps its fieldless `{}` input but advances to a
  documented 0.8 output contract because the closed tool inventory grows from
  five to six tools. The handshake gains the additive capability
  `targeted_object_inspection`, required only for inspection; an old same-
  version bridge degrades health rather than breaking existing tools.
- Doctor remains diagnostic-only with exactly 19 checks; schema advances to
  `cadforge.doctor/0.8.0` for inventory/alignment visibility only.
- Packaging: deterministic wheel, sdist, staged add-on, and alpha bundle with
  strict manifests and component checksums; repeated builds are byte-identical.

## Preserved boundaries

No mutation, recompute, transaction, Shape/topology/mesh access, placement
writes, links, expressions, arbitrary property lookup, `PropertiesList` dumps,
filesystem/shell/Python execution, pagination, or caller-controlled views.
Hierarchy and semantic relationships remain deferred to 006H. Integer, unitless
number, enumeration, and bounded-string variants stay deferred until separately
evidenced on native families. Raw exception traces never reach MCP clients.

## Evidence summary

- Independent gates: plan review 02 (`READY FOR IMPLEMENTATION`), code review 03
  and runtime fix review 14 (`READY FOR REAL GUI SMOKE`), and a fresh
  post-remediation freeze review returning `READY TO FREEZE 006G`.
- Real GUI attempts 1-10 failed closed during fixture/lifecycle stages and were
  remediated through reviewed bounded diagnostics; attempt 11 completed the full
  real FreeCAD 1.1.1 capture: native fixture matrix, no-active-document and
  empty-document checks, 100 sequential inspections, 12 bounded concurrent
  inspections within the 2.0-second deadline, byte-boundary probes, real public
  MCP calls, doctor observation, ten-observation non-mutation comparison,
  delete/recreate and Stop/Start lifecycle proofs, and verified cleanup with
  installed-parity and no persisted credentials.
- Attempt 11 initially failed only strict evidence validation. Two validator
  defects were fixed with regressions: order-sensitive canonical JSON
  comparisons (`json_object_key_order_misclassified`) and a pre-runtime
  exact-six-name membership expectation that contradicted real FreeCAD Body
  Origin listings, confirmed by a console-mode ground-truth probe reproducing
  the exact 14-name inventory.
- Final automated gate on this state: Ruff PASS; format PASS (123 files);
  Pyright 0 findings; pytest 794 passed in ~105 s; Bandit medium/high 0;
  pip-audit clean after locking pip 26.2.1 above PYSEC-2026-3721 (local
  unpublished-package skip only); strict evidence validation of the attempt-11
  artifacts PASS; deterministic double builds of wheel/sdist, add-on, and
  bundle byte-identical.

Product version is 0.8.0. Bridge 0.1.0 and protocol 0.1 are unchanged. The next
core milestone is 006H (native hierarchy/semantics); the generation track is
prioritized ahead of it by owner direction.
