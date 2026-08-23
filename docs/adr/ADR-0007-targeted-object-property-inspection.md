# ADR-0007: Targeted Typed Object Inspection

## Status

Approved for 006G implementation by independent Plan Review 02. Not yet
accepted or frozen; code, runtime, evidence, and freeze reviews remain.

## Context

Frozen 006D gives callers stable opaque object IDs from
`document.list_objects`. Frozen 006E proves lifecycle-safe read-only relation
capture using the same generation coordinator and prepared dispatcher
completion. The public 006F surface exposes those capabilities but has no way
to ask for a bounded typed description of one exact object.

FreeCAD objects expose a large dynamic property surface. Accepting arbitrary
property names, using `PropertiesList`, calling caller-selected methods, or
serializing proxy values would turn read-only inspection into an unsafe
reflection API. A targeted result must also reject IDs that belong to an old
bridge generation, a deleted/recreated object, another document, or an
ambiguous lifecycle.

## Decision

006G adds one internal method and one public tool:

```text
object.inspect
cadforge_inspect_object
```

The public input contains exactly one strict string `object_ref` whose JSON
schema is `^obj_[A-Za-z0-9_-]{22}$`, length 26, with no additional properties.
Only after Pydantic validates that wire string does the public service convert
it once to frozen `ObjectSessionId`. The bridge input contains exactly one
`object_id` and validates the same grammar. Neither input contains a property
selector, detail level, FreeCAD name, label, index, cursor, or traversal
instruction.

The internal success schema is a new strict
`targeted-object-inspection/0.1` result. It carries the frozen document,
object, snapshot, and identity-session IDs; safe Name/Label/TypeId metadata;
one capability classification; sorted typed property entries; exact omission
records; and fixed complete/non-truncated scope metadata.

The only production value variants are:

- Boolean: exactly `{"kind":"boolean","value":true|false}`;
- finite quantity: exactly
  `{"kind":"quantity","number":<finite float>,"unit":"mm"|"deg","display":<canonical>}`.

Variants are discriminated strict schemas. There is no generic JSON value.
Integer, unitless number, enumeration, and string property variants are not
advertised or emitted in 006G because no useful native production descriptor
has yet passed pinned-runtime evidence and review.

## Static registry

One immutable registry maps exact reviewed FreeCAD TypeIds to exact descriptor
tuples. Each descriptor fixes property ID, source name, exact accepted FreeCAD
property TypeId, output kind, group, canonical unit, required presence,
numeric/encoded bounds, ordering key, fixed sanitizer, and future-write class
`inspectable_only`.

Only descriptor constants may flow into `getTypeIdOfProperty` and
`getPropertyByName`. Caller data cannot reach those APIs. A Boolean property
must return exact built-in `bool`. A Quantity property must support only the
fixed `getValueAs(descriptor.unit)` conversion and fixed `.Value` scalar read;
the converted scalar must be a non-Boolean finite `int` or `float`, is
normalized to float with negative zero converted to `0.0`, and must satisfy the
descriptor's closed range. Display is `format(number, ".15g") + " " + unit`,
with a formatted negative zero replaced by `0`. Null, custom containers,
unexpected proxy shapes, alternate accessors, or conversion failure fail
closed. The adapter never reads `PropertiesList`, Shape, geometry, placement,
expressions, links, or arbitrary attributes.

The initial curated families are `Part::Box`, `Part::Cylinder`, and
`PartDesign::Pad`. Their exact native Length/Angle/Boolean properties are the
only production descriptors. Body, Sketch, and Group are metadata-only.
Synthetic `CadForge*` custom properties are prohibited from the production
registry and may exist only in isolated schema fakes. Unknown, Python-proxy,
and unsafe container types fail closed as unsupported.

## Identity resolution

Object resolution is a new read-only facade over existing immutable generation
state, not a new map or observer. On the GUI thread it:

1. validates the current generation and object-lifecycle capability;
2. finds exactly one `ObjectIdentityEntry` with the requested opaque ID;
3. verifies generation marker, live document/object lifecycle epochs, and the
   matching `DocumentIdentityEntry`;
4. verifies that the entry's document is the active document;
5. verifies `object.Document is document` and
   `document.getObject(internal_name_at_assignment) is object`;
6. returns private live handles plus the exact base-state reference.

Zero or multiple matches, dead references, Name invalidation, deleted or
recreated objects, document mismatch, old generation, and lifecycle ambiguity
return `STALE_OBJECT_ID`. Resolution never falls back to Name, Label, index,
path, repr, hash, or Python identity.

## Capture and completion

The GUI-thread adapter allows at most two attempts. Each attempt resolves the
ID, reads a first metadata/property fingerprint, re-resolves and reads a second
fingerprint, then prepares one existing-object snapshot and performs final
active-document, membership, lifecycle, scalar, property, generation, and
revision checks.

Stable success is encoded before dispatcher handoff. The existing
`PreparedDispatchResult` contains canonical bytes and the proposed snapshot
state. The dispatcher completion lock remains the only route to
`commit_prepared`. Timeout, Stop, abandonment, stale generation, revision
conflict, schema failure, byte failure, and transport abandonment commit no
new snapshot or identity state.

The only nested lock order remains:

```text
dispatcher completion lock
    -> bridge-generation coordinator lock
```

No proxy dereference, FreeCAD call, schema validation, encoding, random source,
Qt call, socket work, or logging occurs under the coordinator lock.

## Bounds and encoding

The registry has at most 16 properties for one type; the selected native types
have exactly three descriptors each. Length values are in `[0, 1e9]` mm and
Angle values are in `[0, 360]` deg. Numbers must be finite. Each canonical
display is at most 32 ASCII bytes. The internal output is ASCII-safe canonical
JSON plus one newline and must be at most 65,536 bytes including that newline.

006G does not partially truncate a targeted result. A success is
`complete=true`, `truncated=false`, `ordering=property_id_ascending`, and
`inspection_scope=curated_type_registry`. An oversized result becomes the
frozen inspection limit error before prepared state can commit.

The public MCP layer measures the aliased public structured-result object with
the same ASCII-safe compact JSON settings but without a newline, matching the
frozen public contract. It separately enforces at most 65,536 bytes. The
maximum legal targeted result is computed from the final registry and value
bounds; if it cannot approach the ceiling, evidence proves that maximum plus
the shared encoder's independent 65,536/65,537 boundary rather than fabricating
a padded real fixture.

## Envelopes and compatibility

Domain success and domain failures use top-level `InspectionResultEnvelope`.
Authentication, malformed request, invalid dispatch params, dispatcher,
timeout, Stop, and shutdown failures use unchanged `ResponseEnvelope`.
`ResponseEnvelope.error` is not widened and domain envelopes are not nested.

The product advances to 0.8.0. Health, active-document, list-objects, and
dependencies retain frozen 0.7 input/data/result/error schemas. Capabilities
retains input exactly `{}` but uses new `cadforge-read-only/0.8` data and
`cadforge.tool-result/0.8` / `cadforge.error/0.8` envelopes. Inspection uses a
new strict input plus new 0.8 data/result/error schemas. Bridge protocol 0.1
and bridge version 0.1.0 remain stable; the handshake adds
`targeted_object_inspection`.

`document_read` continues to gate the four document tools. The new handshake
capability additionally gates only inspection. Its absence prevents dispatch,
marks inspection unavailable while preserving otherwise compatible old tools,
degrades the existing public-health `package_bridge_alignment` layer, and
makes the existing doctor `versions.alignment` check non-healthy without
adding a twentieth check.

## Consequences

- Callers can inspect only objects they first learned from the current bridge
  identity session.
- Label changes preserve IDs; Name changes, delete/recreate, close, and
  Stop/Start invalidate old IDs under frozen lifecycle semantics.
- Supported property coverage is deliberately small and may return
  metadata-only capability or a structured unsupported error.
- Property access remains auditable because every source name is a repository
  constant.
- Minor-version clients must account for the changed capabilities response and
  sixth discovered tool; frozen health/active/list/dependencies 0.7 responses
  remain valid.

## Rejected alternatives

- Extending the nonexistent `cadforge_object_summary` tool.
- Adding `object_ref` to the frozen fieldless capabilities request.
- Caller-selected property names, groups, detail modes, or paths.
- Generic `getattr`, generic `getPropertyByName`, `PropertiesList`, or raw
  property dictionaries.
- Geometry, Shape, topology, placement, links, expressions, hierarchy, or
  impact in 006G.
- A second identity map, lifecycle observer, lock, or commit path.
- Partial property truncation or pagination for a static tiny registry.
- Bumping every frozen legacy result envelope merely to add one tool.
- Advertising fixture-only custom `CadForge*` properties as product support.
- Conflating the newline-inclusive bridge line with newline-free public MCP
  structured-result sizing.
