# Issue 006G ExecPlan: Targeted Object And Typed Property Inspection

This is a living execution plan. It is approved for 006G implementation and is
not frozen. Independent Plan Review 02 returned exactly
`READY FOR IMPLEMENTATION`; later code, runtime, evidence, and freeze gates
remain mandatory.

## Purpose

Add one bounded read-only capability that accepts an opaque object identity
from the frozen active-document object listing and returns a strict typed
description of reviewed scalar properties for that exact current live FreeCAD
object.

## User value

Today a client can discover object identities, safe names, types, visibility,
and direct dependencies, but it cannot answer basic questions such as a Box's
length or a Cylinder's radius without unsafe reflection. 006G makes a small set
of those facts directly inspectable with explicit units and lifecycle honesty.

## Frozen baseline

- frozen commit: `e727afea8db9818ec60f5850f77000dca65b4c93`;
- frozen tag: `setup-doctor-alpha-v0.7.1`;
- implementation branch: `feat/006g-targeted-object-property-inspection`;
- package 0.7.1, bridge 0.1.0, protocol 0.1;
- exactly five public read-only MCP tools;
- one authenticated loopback bridge on `127.0.0.1`;
- GUI-thread `MainThreadDispatcher` with terminal lifecycle;
- one immutable `BridgeGenerationStateCoordinator`;
- callback-backed document/object lifecycle and opaque IDs;
- prepared completion for document, object-list, and dependency successes;
- top-level `InspectionResultEnvelope` for inspection outcomes;
- canonical JSON line ceiling 65,536 bytes including newline;
- deterministic 006F.1 doctor, add-on staging, and alpha bundle;
- baseline gate: Ruff, format, Pyright, and 689 tests passed.

## Work reconciliation

The reconciliation is recorded in
`docs/project-control/006g-work-reconciliation.md`. W-04 is the selected
advisory product source. Repository contracts override its nonexistent
`cadforge_object_summary`, optional capabilities input, caller-selected views,
larger payload/deadline, and broad placement/geometry/relationship scope.

Accepted product principles are curated typed values, explicit units, honest
capability, exact opaque identity, fail-closed access, deterministic bounds,
and representative real-runtime proof.

## Scope

006G adds exactly:

- one strict internal request, `object.inspect`;
- one proposed internal result, `targeted-object-inspection/0.1`;
- one immutable static property registry;
- one read-only resolver over existing generation state;
- one two-attempt GUI-thread adapter using prepared completion;
- one typed bridge-client method;
- one public MCP tool, `cadforge_inspect_object`;
- 0.8 public discovery/version, doctor, package, and bundle alignment;
- automated, staged, real-FreeCAD, evidence-validator, and review gates.

## Explicit non-goals

006G does not add arbitrary property names, arbitrary `getattr`, arbitrary
`getPropertyByName`, `PropertiesList`, caller-selected detail/groups, Shape,
geometry, topology, mesh, placement, expressions, formulas, links, recursive
traversal, hierarchy, impact, mutation, recompute, transactions, save/open,
export, selection/visibility changes, files, shell, Python, CAD Skills,
artifact/viewer sidecars, installer GUI, updater, or public launch.

006H is not started.

## Existing architecture

```text
MCP client
  -> FastMCP strict public input
ReadOnlyPublicService
  -> typed BridgeClient
authenticated loopback RequestEnvelope
  -> explicit OpenCADBridge method routing
MainThreadDispatcher
  -> queued Qt GUI-thread operation
targeted adapter
  -> generation-state resolver + static registry
PreparedDispatchResult
  -> dispatcher completion lock -> generation coordinator commit
canonical top-level InspectionResultEnvelope
```

No FreeCAD proxy crosses from the GUI operation to a handler or MCP process.

## Selected public MCP tool

```text
cadforge_inspect_object
```

Description: inspect the curated typed properties of one exact current object
returned by `cadforge_list_objects`; read-only, bounded, and lifecycle scoped.

Input schema:

```json
{"object_ref":"obj_AAAAAAAAAAAAAAAAAAAAAA"}
```

`object_ref` is a strict public string, not a Pydantic dataclass field. Its
generated JSON schema has exactly one required property, no additional
properties, `type: string`, length 26, and pattern
`^obj_[A-Za-z0-9_-]{22}$`. After public validation succeeds, the service
performs one explicit conversion to frozen `ObjectSessionId`; only that typed
value may reach `BridgeClient.inspect_object`. Unknown fields, Name, Label,
index, property selector, detail, group, cursor, and traversal arguments are
rejected before bridge construction.

## Selected bridge method

```text
object.inspect
```

The bridge request is:

```json
{
  "protocol_version":"0.1",
  "request_id":"req_006g_example",
  "session_token":"<ephemeral local credential>",
  "method":"object.inspect",
  "params":{"object_id":"obj_AAAAAAAAAAAAAAAAAAAAAA"}
}
```

The token shown is a placeholder and is never evidence. `ObjectInspectRequest`
accepts exactly one `object_id`, rejects unknown fields, and constructs
`ObjectSessionId` during pre-dispatch validation.

## Request contract

Validation order is:

1. generic `RequestEnvelope` and protocol validation;
2. authentication and forbidden-method screening;
3. exact `ObjectInspectRequest` validation;
4. static method lookup;
5. dispatcher lookup and submission.

Malformed or extra params return `INVALID_DISPATCH_PARAMS`, retryable false,
in a generic `ResponseEnvelope`. They do not touch the dispatcher queue, Qt
signal, resolver, registry, adapter, random source, or generation state.

## Result-schema decision

No frozen 006B-006F schema can represent typed property variants and honest
per-object capability. Add one schema marked:

```text
targeted-object-inspection/0.1 - PROPOSED FOR 006G, NOT FROZEN
```

`TargetedObjectInspection` has exactly:

- `schema_version`;
- `document_id`, `object_id`, `snapshot_id`, `identity_session_id`;
- `internal_name`, `label`, `type_id`;
- `capability`;
- `properties`;
- `omissions`;
- `complete=true`;
- `truncated=false`;
- `ordering=property_id_ascending`;
- `inspection_scope=curated_type_registry`.

`ObjectInspectionCapability` has classification
`curated_properties|metadata_only`, cost `low`, sorted supported groups,
property count, and `write_enabled=false`.

`TypedPropertyEntry` has property ID, label, group, one discriminated typed
value, source `freecad_property`, confidence `reported`, and
`editable=false`. `PropertyOmission` contains only a registry property ID and
one stable reason `property_absent`; runtime read/type/value failures do not
become omissions and instead fail closed.

The discriminated value union has only these production variants; every model
is strict, frozen, and rejects unknown fields:

```json
{"kind":"boolean","value":true}
{"kind":"quantity","number":10.0,"unit":"mm","display":"10 mm"}
```

`BooleanPropertyValue` has exactly `kind=boolean` and exact built-in Boolean
`value`. `QuantityPropertyValue` has exactly `kind=quantity`, a non-Boolean
finite float `number`, `unit=mm|deg`, and a server-generated ASCII `display`
of at most 32 encoded bytes. There is no generic JSON value, implicit
coercion, nullable value, or fallback variant. Integer, unitless number,
enumeration, and bounded-string variants are not advertised or emitted in
006G without a separately evidenced native descriptor and focused review.

Exact successful Box wire result:

```json
{
  "protocol_version":"0.1",
  "request_id":"req_006g_example",
  "ok":true,
  "result":{
    "schema_version":"targeted-object-inspection/0.1",
    "document_id":"doc_BBBBBBBBBBBBBBBBBBBBBB",
    "object_id":"obj_AAAAAAAAAAAAAAAAAAAAAA",
    "snapshot_id":"snap_CCCCCCCCCCCCCCCCCCCCCC",
    "identity_session_id":"ids_DDDDDDDDDDDDDDDDDDDDDD",
    "internal_name":"Box",
    "label":"Fixture Box",
    "type_id":"Part::Box",
    "capability":{
      "classification":"curated_properties",
      "cost":"low",
      "supported_groups":["dimensions"],
      "property_count":3,
      "write_enabled":false
    },
    "properties":[
      {"property_id":"height","label":"Height","group":"dimensions","value":{"kind":"quantity","number":30.0,"unit":"mm","display":"30 mm"},"source":"freecad_property","confidence":"reported","editable":false},
      {"property_id":"length","label":"Length","group":"dimensions","value":{"kind":"quantity","number":10.0,"unit":"mm","display":"10 mm"},"source":"freecad_property","confidence":"reported","editable":false},
      {"property_id":"width","label":"Width","group":"dimensions","value":{"kind":"quantity","number":20.0,"unit":"mm","display":"20 mm"},"source":"freecad_property","confidence":"reported","editable":false}
    ],
    "omissions":[],
    "complete":true,
    "truncated":false,
    "ordering":"property_id_ascending",
    "inspection_scope":"curated_type_registry"
  },
  "error":null
}
```

Exact stale-ID domain result:

```json
{
  "protocol_version":"0.1",
  "request_id":"req_006g_stale",
  "ok":false,
  "result":null,
  "error":{"schema_version":"inspection-error/0.1","code":"STALE_OBJECT_ID","retryable":false,"message_code":"stale_object_id"}
}
```

Exact invalid-params infrastructure result:

```json
{
  "protocol_version":"0.1",
  "request_id":"req_006g_invalid",
  "ok":false,
  "result":null,
  "error":{"code":"INVALID_DISPATCH_PARAMS","retryable":false,"message":"Dispatcher request parameters are invalid."}
}
```

The new schema is added to the closed canonical-result discriminator in
`InspectionResultEnvelope`. Existing result schemas are not modified.

## Typed property registry

Create `typed_property_registry.py` in the add-on. The registry is an immutable
mapping from exact TypeId to an immutable `ObjectTypeDescriptor` containing at
most 16 `PropertyDescriptor` constants.

Each descriptor fixes:

- stable lower-snake-case property ID;
- user label;
- group `dimensions|state|metadata`;
- exact FreeCAD property source name;
- exact accepted FreeCAD property TypeId;
- value kind;
- required presence;
- canonical unit where applicable;
- exact property-type probe `getTypeIdOfProperty(constant_source_name)`;
- exact value read `getPropertyByName(constant_source_name)`;
- for quantities only, fixed `getValueAs(constant_unit)` then fixed `.Value`;
- accepted concrete return shape and nullability `never`;
- numeric range and maximum canonical encoded bytes;
- canonicalization and sanitizer;
- deterministic ordering key equal to property ID;
- future-write classification exactly `inspectable_only`.

The registry itself contains no FreeCAD proxy and accepts no caller input.

Initial exact descriptors:

| Object TypeId | Property ID | FreeCAD source | Accepted property TypeId | Output |
| --- | --- | --- | --- | --- |
| `Part::Box` | `length` | `Length` | `App::PropertyLength` | quantity mm, required |
| `Part::Box` | `width` | `Width` | `App::PropertyLength` | quantity mm, required |
| `Part::Box` | `height` | `Height` | `App::PropertyLength` | quantity mm, required |
| `Part::Cylinder` | `radius` | `Radius` | `App::PropertyLength` | quantity mm, required |
| `Part::Cylinder` | `height` | `Height` | `App::PropertyLength` | quantity mm, required |
| `Part::Cylinder` | `angle` | `Angle` | `App::PropertyAngle` | quantity deg, required |
| `PartDesign::Pad` | `length` | `Length` | `App::PropertyLength` | quantity mm, required |
| `PartDesign::Pad` | `midplane` | `Midplane` | `App::PropertyBool` | boolean, required |
| `PartDesign::Pad` | `reversed` | `Reversed` | `App::PropertyBool` | boolean, required |

`PartDesign::Body`, `Sketcher::SketchObject`, and
`App::DocumentObjectGroup` are exact metadata-only descriptors. Exact aliases
observed in FreeCAD 1.1.1 may be added only after fake and real evidence plus
focused review. The registry builder rejects every source name beginning with
`CadForge`; fixture-only custom properties cannot become production support.
`App::Feature`, `App::FeaturePython`, unknown TypeIds, dynamic proxy families,
and unreviewed containers are unsupported.

Exact per-descriptor value rules are:

| Descriptor family | Accepted value | Closed range | Canonicalization |
| --- | --- | --- | --- |
| Boolean | exact built-in `bool`; null and integer `0/1` rejected | `false|true` | unchanged |
| Length | fixed `getValueAs("mm").Value`; exact non-Boolean built-in `int|float` | `0 <= value <= 1e9` mm | `float(value)`; `-0.0` becomes `0.0` |
| Angle | fixed `getValueAs("deg").Value`; exact non-Boolean built-in `int|float` | `0 <= value <= 360` deg | `float(value)`; `-0.0` becomes `0.0` |

All numbers must be finite. Quantity display is exactly
`format(number, ".15g") + " " + unit`; formatted `-0` is replaced with `0`.
The display must be ASCII and at most 32 bytes. Property absence is an error
for these required native descriptors. Type mismatch, null, subclass/custom
numeric/container results, conversion failure, range failure, or encoded-bound
failure is fail-closed. Every property API argument comes from the immutable
descriptor constant; there is no alternate accessor or serializer.

## Property categories

006G supports only:

- exact Boolean;
- length quantity in millimetres;
- angle quantity in degrees.

Identity Name, Label, and TypeId remain top-level fields and are not duplicated
as properties. Visibility already exists in the frozen object listing and is
not reread here. Vector, rotation, reference, reference-list, bounding-box,
status, unavailable, geometry, placement, relationship, and provenance values
are deferred.

## Unit handling

Length and angle descriptors carry server constants `mm` and `deg`. The
adapter first proves the exact property TypeId, reads the exact descriptor
property, then performs only the corresponding fixed conversion on the
returned Quantity. No caller unit or property name is accepted.

The normalized numeric value must be a finite float. The display string is
generated by the exact `.15g` rule above from the normalized number and
canonical unit; FreeCAD localized display text is not serialized. `NaN`,
infinities, unknown dimensions, conversion failure, unexpected quantity shape,
custom numeric subclasses, and out-of-range values fail closed.

## Capability reporting

Every success includes one capability classification:

- `curated_properties`: all exact required descriptors are present and valid;
- `metadata_only`: the reviewed TypeId supports only safe top-level metadata.

Supported groups and property count are derived from the actual returned
entries. The initial registry has no optional descriptors, so successful
curated and metadata-only results have no omissions; the omission schema
remains bounded for future independently reviewed additions. Unsupported
TypeIds return a domain failure, not a misleading metadata-only success.

## Identity resolution

Add a narrow GUI-thread-only resolver to the existing identity/lifecycle
facade. It scans the current immutable state for the requested
`ObjectSessionId`; it creates no map, observer, ID, or state mutation.

Resolution must prove:

- active generation and current identity session;
- object lifecycle capability available;
- exactly one matching current-generation `ObjectIdentityEntry`;
- one matching live document entry and document lifecycle epoch;
- one matching live object lifecycle record and object epoch;
- requested object is in the current active document;
- `object.Document is active_document`;
- `active_document.getObject(entry.internal_name_at_assignment) is object`;
- entry Name and live object Name agree.

The resolver returns a private immutable structure with the object/document
proxies, current handles, identity IDs, internal name, and exact base-state
reference. It is never serialized.

All valid but noncurrent IDs map to `STALE_OBJECT_ID`: unknown, old session,
foreign active document, closed document, Name-invalidated, deleted,
recreated, dead reference, and ambiguous match. A malformed ID never dispatches.

## Lifecycle behavior

- Label change preserves the object ID and may change returned label after a
  stable request.
- Name callback follows frozen invalidation and the old ID becomes stale.
- Delete/recreate receives a new ID through the next listing; old ID stays
  stale even if Name or Label is reused.
- Document close invalidates its IDs.
- Stop clears the generation. Start creates a new coordinator, lifecycle
  binding, identity session, dispatcher, and server. Old IDs cannot resolve.
- No resolver fallback uses Name, Label, path, index, hash, repr, or Python
  identity.

## Capture consistency

At most two attempts run entirely on the FreeCAD GUI thread.

For each attempt:

1. resolve the object ID and exact base generation state;
2. read active-document and object metadata plus all descriptor types/values
   into private immutable scalars;
3. read the active document again and resolve the same object ID again;
4. require exact proxy, document, lifecycle epochs, Name, Label, TypeId,
   property presence/type/value, active-document membership, and generation
   revision equality;
5. call existing `prepare_object_snapshot` for exactly that already identified
   object and require the prepared object ID equals the request ID;
6. construct and schema-validate the result and exact canonical envelope;
7. revalidate active document, membership, lifecycle, metadata, properties,
   base-state reference, and revision one final time;
8. hand one `PreparedDispatchResult` to dispatcher completion.

Attempt one instability discards all provisional references and prepared state
before attempt two. Attempt two instability returns sanitized
`FREECAD_INSPECTION_FAILED` with a stable message code. No sleep, polling,
recursion, recompute, event-loop nesting, or unbounded retry exists. Earlier
attempt errors cannot override the final attempt outcome.

## Ordering

- registry descriptors are declared uniquely and normalized by property ID;
- result properties sort by property ID ascending;
- omissions sort by property ID ascending;
- supported groups sort lexically;
- top-level model dumps use one fixed field order.

## Bounds

- maximum descriptors per object type: 16;
- maximum omission entries: 16;
- length: finite `[0, 1e9]` mm;
- angle: finite `[0, 360]` deg;
- canonical quantity display: at most 32 ASCII bytes;
- capture attempts: 2;
- bridge timeout: 2.0 seconds;
- response line: 65,536 bytes including newline.

## Truncation

Targeted inspection does not paginate or partially truncate. Static registry
size and value bounds make a complete result the only success shape:

```text
complete=true
truncated=false
next_cursor absent
```

If a bounded but legal result cannot fit the exact byte ceiling, return
`INSPECTION_LIMIT_EXCEEDED/response_size_limit_exceeded` and commit no
snapshot. The public layer translates it to `RESPONSE_TOO_LARGE`.

## Exact byte enforcement

The adapter uses the frozen encoder:

```python
json.dumps(
    envelope.model_dump(mode="json"),
    separators=(",", ":"),
    ensure_ascii=True,
    allow_nan=False,
).encode("utf-8") + b"\n"
```

Known success and conflict lines are encoded before handoff. Internal bridge
measurement is the complete aliased `InspectionResultEnvelope` line including
its one trailing newline: 65,536 bytes is accepted and 65,537 is rejected with
zero socket writes.

Public MCP measurement is separate: compact ASCII-safe canonical JSON of the
aliased public structured-result object, without a newline, matching frozen
006F behavior. It independently enforces at most 65,536 bytes. Tests compute
the maximum legal targeted result from the final registry, maximum request ID,
and value/text bounds. If that maximum is below the ceiling, evidence records
the computed maximum and uses the shared encoder/writer's exact 65,536/65,537
regression; it does not fabricate padded properties, claim a near-boundary
real targeted fixture, introduce partial truncation, or conflate the layers.

## Prepared completion

Stable success calls existing `IdentitySession.prepare_object_snapshot` with
one current object and wraps the selected one-object state change in
`PreparedDispatchResult`. The dispatcher completion lock decides exactly one
terminal path:

- commit and return success;
- revision/generation conflict and return preencoded failure;
- timeout/Stop/abandon and discard;
- transport later writes the already selected canonical bytes.

No identity or snapshot commits inside the adapter. No alternate coordinator
or completion branch is added. Cleanup is exact once; existing non-provisional
references are never cleared by retry cleanup.

## Error mapping

| Condition | Internal shape | Public code |
| --- | --- | --- |
| No active document | `NO_ACTIVE_DOCUMENT/no_active_document` domain error | `NO_ACTIVE_DOCUMENT` |
| Valid but noncurrent object ID | `STALE_OBJECT_ID/stale_object_id` domain error | `STALE_OBJECT_ID` |
| Unsupported TypeId/proxy family | `FREECAD_INSPECTION_FAILED/unsupported_object_type` | `OPERATION_UNAVAILABLE` |
| Required property missing | `FREECAD_INSPECTION_FAILED/required_property_unavailable` | `OPERATION_UNAVAILABLE` |
| Unexpected property type | `FREECAD_INSPECTION_FAILED/property_type_mismatch` | `INTERNAL_INVARIANT_FAILURE` |
| Unsafe/oversized property value | `FREECAD_INSPECTION_FAILED/property_value_rejected` | `OPERATION_UNAVAILABLE` |
| Unstable after two attempts | `FREECAD_INSPECTION_FAILED/object_property_snapshot_unstable` | `OPERATION_UNAVAILABLE` |
| Exact result too large | `INSPECTION_LIMIT_EXCEEDED/response_size_limit_exceeded` | `RESPONSE_TOO_LARGE` |
| Invalid params | generic `INVALID_DISPATCH_PARAMS` | `INVALID_REQUEST` |
| Dispatcher timeout | generic `DISPATCHER_TIMEOUT` | `REQUEST_TIMEOUT` |
| Stop/shutdown/unavailable | existing generic bridge error | existing bridge translation |

Errors contain stable codes only. Raw FreeCAD, Pydantic, Python, PySide, path,
repr, property value, or exception text does not cross the bridge.

## Threading and lock order

- socket-handler threads validate bytes, auth, and params but never inspect a
  proxy or identity entry;
- all object resolution, proxy comparison, property access, and exact capture
  occurs in the dispatched GUI operation;
- dispatcher queue lock is released before Qt emit and wait;
- no identity/generation lock is held during FreeCAD reads;
- prepared completion keeps the frozen nested order: completion lock then
  coordinator lock;
- no call from a coordinator critical section reaches Qt, FreeCAD, schema,
  random, encoder, socket, logger, or handler;
- old-generation results cannot observe or commit against a new coordinator.

## Start/Stop behavior

Start constructs one new coordinator, observer binding, identity session,
dispatcher operation closure, and bridge server before accepting work. The
operation map includes `object.inspect` statically; remote registration remains
impossible.

Stop rejects new requests, cancels queued work, abandons executing late
results, detaches the observer, clears generation state, and releases runtime
objects. Repeated Stop is safe. Stop -> Start creates a new identity session
and makes every old object ID stale.

## Security

- loopback-only authenticated bridge and constant-time credential comparison;
- explicit public, bridge-client, bridge-server, dispatcher, TypeId, and
  property descriptor allowlists;
- no arbitrary input reaches any property API;
- no dynamic imports, eval, exec, macros, shell, files, network, or Python
  console surface;
- no mutation, recompute, transaction, save, open, export, visibility, or
  selection operation;
- no token or arbitrary property value in logs/evidence;
- fixed bounds before collection, conversion, schema, and serialization work.

## Sanitization

Name, Label, TypeId, and display values use strict bounded validators that
reject controls, bidi controls, paths, traceback text, repr/memory-address
forms, credential markers, and secret-like values. Numbers reject booleans,
custom subclasses, NaN, infinity, negative zero on wire, and excess magnitude.
Error messages are fixed codes. Evidence stores only approved schema values
and sanitized summaries.

## Non-mutation proof

Real smoke captures matching before/after maps after fixture setup for:

- active/open documents and active document identity;
- document Name/Label, modified state, object count/order;
- object Name/Label/TypeId and each approved inspected value;
- direct dependency fingerprint;
- selection, visibility, active workbench;
- safely observable transaction/recompute state;
- observer capability, listener, and process state.

The adapter must not call recompute or any setter. `not_observable` is recorded
only where the approved validator permits it and never counts as PASS.

## Public MCP integration

Add strict `InspectObjectInput(object_ref: str)` with the exact grammar above
and explicit post-validation `ObjectSessionId` conversion. The 0.8 result model
mirrors the internal typed data with public `*_ref` field names. The service
validates runtime compatibility and the handshake capability before dispatch,
calls only `BridgeClient.inspect_object`, translates structured errors,
creates a safe correlation ID, and enforces exact public bytes.

The exact public version split is:

| Tool | Input | Data/contract | Result | Error |
| --- | --- | --- | --- | --- |
| `cadforge_health` | frozen 0.7 | frozen 0.7 | `cadforge.tool-result/0.7` | `cadforge.error/0.7` |
| `cadforge_active_document` | frozen 0.7 | frozen 0.7 | `cadforge.tool-result/0.7` | `cadforge.error/0.7` |
| `cadforge_list_objects` | frozen 0.7 | frozen 0.7 | `cadforge.tool-result/0.7` | `cadforge.error/0.7` |
| `cadforge_dependencies` | frozen 0.7 | frozen 0.7 | `cadforge.tool-result/0.7` | `cadforge.error/0.7` |
| `cadforge_capabilities` | exact frozen `{}` | `cadforge-read-only/0.8` | `cadforge.tool-result/0.8` | `cadforge.error/0.8` |
| `cadforge_inspect_object` | strict new 0.8 string input | new typed 0.8 data | `cadforge.tool-result/0.8` | `cadforge.error/0.8` |

The 0.8 capabilities data schema explicitly permits exactly the six public
tool literals and six entries, adds `targeted_inspection_compatible`, the
targeted-property limits, and targeted-inspection support, and continues to
report writes, arbitrary Python, and arbitrary property access as false. Its
input remains fieldless, but its exact output is a documented compatibility
break from the old closed five-entry capabilities payload.

Per-tool availability is exact: health and capabilities are locally
available; the four frozen document tools require compatible runtime, bridge,
protocol, and `document_read`; inspection additionally requires
`targeted_object_inspection`. A new MCP paired with an old same-version bridge
does not dispatch inspection, reports it unavailable, and keeps otherwise
compatible frozen tools usable. The existing health schema remains 0.7; its
`package_bridge_alignment` layer is `degraded` with fixed remediation when the
bridge version matches but the targeted capability is absent.

Product and import-package version advance to 0.8.0. Bridge 0.1.0 and protocol
0.1 remain unchanged because the method is additive and capability-negotiated.

## Doctor and bundle updates

Doctor expects exactly six public tools, product 0.8.0, and the new staged
modules. Doctor schema advances to `cadforge.doctor/0.8.0`; diagnostics,
sanitization, exit semantics, and no-repair policy stay unchanged. The check
count and order remain exactly 19. Existing `versions.alignment` requires
`targeted_object_inspection` when a running bridge is connected; missing or
malformed capability is non-healthy with fixed restart/install remediation.
`bridge.version` continues to report version only. New files with an old
running process therefore cannot produce a fully healthy 0.8 doctor report.

Alpha bundle advances to `cadforge-alpha-0.8.0` and
`cadforge.alpha-bundle/0.8.0`. It includes the 0.8 wheel, staged add-on,
contracts, runbooks, checksums, and exact source commit/dirty provenance.
Archive safety, deterministic timestamps, component allowlists, and external
backup rules remain frozen.

## Unit-test plan

- exact public string discovery schema, request method, object ID conversion,
  grammar, missing/null/object/array/integer/whitespace/bad-prefix/bad-length/
  bad-alphabet/unknown fields, canonical request, and envelope separation;
- Boolean and Quantity result/value/capability/omission models, strict
  unknown-field rejection, finite/range/negative-zero/display bounds, units,
  ordering, and canonical wire;
- registry immutability, uniqueness, max size, exact type/property names, no
  caller data path, `CadForge*` rejection, exact API names/call counts, and
  metadata-only/unsupported families;
- resolver current ID, label stability, Name invalidation, delete/recreate,
  document close/switch, old generation, unknown ID, ambiguity, and no fallback;
- prepared success, timeout, Stop, revision conflict, abandonment, stale
  generation, exact-once cleanup, and no state commit on failure;
- exact newline-inclusive bridge and newline-free public size rules; shared
  writer 65,536 accepted and 65,537 rejected; computed maximum targeted result.

## Fake-FreeCAD test plan

- native Box, Cylinder, Pad, Body, Sketch, and Group fixtures;
- exact Boolean, Length, and Angle values;
- required absence, unexpected property type, null, Boolean-as-number, custom
  numeric/container subtype, NaN, infinity, negative zero, range/display
  boundary, unsafe proxy, conversion failure, and unsupported TypeId;
- stable one attempt, first unstable then stable, two unstable, deletion,
  label/property change, lifecycle revision conflict, active switch;
- exact property/read counts, no `PropertiesList`, no Shape, no recompute,
  no iteration/reflection, and no mutation;
- 100 sequential and 12 concurrent requests with stable object ID and unique
  snapshots;
- Stop/Start and delete/recreate stale-ID isolation.

## Bridge-integration plan

- authenticated success and every domain error;
- malformed params rejected before queue/signal/operation/state access;
- explicit allowlist accepts one new method and rejects unknown/forbidden
  markers;
- request correlation, canonical success/error bytes, exact line boundary;
- dispatcher timeout/Stop/late result cannot become success;
- schema-invalid adapter output cannot escape;
- handshake capability is honest;
- missing/duplicate/malformed targeted capability and same-version old bridge
  are handled without dispatch or loss of otherwise compatible old methods;
- existing handshake/probe/active/list/dependency methods regress unchanged.

## Public MCP client-test plan

- discovery reports exactly six read-only tools with strict schemas and
  annotations;
- inspect success through FastMCP and typed BridgeClient;
- malformed/unknown/stale ID, bridge stopped/auth mismatch/protocol mismatch,
  unsupported type, unstable result, and size error translations;
- existing five names and inputs remain unchanged;
- frozen health/active/list/dependencies 0.7 outputs remain byte-for-byte
  valid; capabilities input remains `{}` while its closed output advances;
- exact 0.8 capabilities/inspection success and error schemas, cross-version
  rejection, per-tool availability, health degradation, and limits;
- no mutation tool and no arbitrary property/detail/group input;
- packaged MCP server call succeeds in a clean environment.

## Packaging plan

- add protocol and add-on modules to exact staging allowlists;
- staged imports work in package mode and FreeCAD entry-file loader mode with
  repository paths absent;
- update wheel/sdist, doctor, alpha manifest, README, contract, quick start,
  release notes, and capability matrix;
- build staged add-on twice and compare hashes;
- build wheel/sdist and alpha bundle twice and compare inventories/hashes;
- verify source/staged and staged/installed parity;
- reject symlink/reparse, traversal, duplicate/case-collision, cache, test,
  evidence, VCS, secret, machine path, and unexpected-file leakage.

## Real FreeCAD smoke plan

After code review says `READY FOR REAL GUI SMOKE`:

1. prove no existing FreeCAD process/listener and scan-path duplicate;
2. back up installed add-on outside every scan path;
3. rebuild, cleanly install, and verify staged/installed parity;
4. create disposable profile and ephemeral credential;
5. launch owned FreeCAD 1.1.1 hidden/minimized with the proven controller;
6. validate loader, commands, bridge handshake, dispatcher, and six MCP tools;
7. run no-document, empty, native Box, Cylinder, Body, Sketch, Pad, Group,
   Boolean, Length, Angle, unsupported, label, Name, delete/recreate,
   old/foreign ID, 100 sequential, 12 concurrent, computed maximum targeted
   size plus shared byte-boundary, Stop/Start, packaged MCP, old-bridge
   capability mismatch, doctor, and non-mutation fixtures;
8. stop bridge, close owned FreeCAD, remove disposable profile/controller
   state, and prove listener/process cleanup.

Human GUI action is requested only if the proven autonomous lifecycle cannot
perform one indispensable action.

## Evidence plan

Create `tests/evidence/targeted-object-inspection/` with validator-defined
pending placeholders before runtime. Required observed evidence covers:

- environment and loader/startup;
- public discovery and handshake capability;
- each supported object/value category and unit;
- metadata-only and unsupported types;
- label, Name, stale, delete/recreate, old/foreign IDs;
- repeated, concurrent, computed targeted maximum, shared byte boundary,
  Stop/Start, and old same-version bridge capability mismatch;
- packaged MCP and doctor;
- non-mutation before/after;
- cleanup and manual report.

The strict validator recomputes schema validity, identity continuity,
fresh snapshots, type/unit/category correctness, ordering, bytes,
repeated/concurrent isolation, stale rejection, non-mutation, cleanup, and
sanitation. Pending mode passes only inventory/schema preparation. Strict mode
must fail until every runtime artifact is observed and PASS. The validator is
never weakened to accept a failing run.

## Expected files

Production and contract files likely to change:

- `packages/protocol/opencad_protocol/object_inspection.py`;
- `packages/protocol/opencad_protocol/inspection_errors.py`;
- `packages/protocol/opencad_protocol/__init__.py`;
- `apps/freecad_addon/OpenCADBridge/typed_property_registry.py`;
- `apps/freecad_addon/OpenCADBridge/targeted_object_adapter.py`;
- `apps/freecad_addon/OpenCADBridge/identity_session.py`;
- `apps/freecad_addon/OpenCADBridge/gui_dispatcher.py`;
- `apps/freecad_addon/OpenCADBridge/bridge_server.py`;
- `apps/freecad_addon/OpenCADBridge/commands.py`;
- `packages/freecad_adapter/opencad_freecad_adapter/bridge_client.py`;
- `apps/mcp_server/opencad_mcp/public_contract.py`;
- `apps/mcp_server/opencad_mcp/tools/public_readonly.py`;
- `apps/mcp_server/opencad_mcp/server.py`;
- doctor, bundle, build, version, documentation, and exact packaging files;
- focused protocol, resolver, registry, adapter, bridge, public, doctor,
  packaging, scope, evidence, and runtime tests.

No external Work file or pre-existing external-CAD repository planning file is
changed.

## Implementation breakdown

1. 006G-A: strict internal request and method allowlist tests.
2. 006G-B: proposed result/value/capability schemas and canonical envelope.
3. 006G-C: immutable exact TypeId/property registry and guards.
4. 006G-D: GUI-thread read-only object-ID resolver over current state.
5. 006G-E: bounded two-phase typed adapter and fake runtime.
6. 006G-F: prepared completion, exact bytes, cleanup, conflict tests.
7. 006G-G: bridge routing and capability integration.
8. 006G-H: typed bridge client and public MCP tool.
9. 006G-I: public discovery, compatibility, health, and version alignment.
10. 006G-J: doctor schema/inventory alignment.
11. 006G-K: staged add-on, distribution, and alpha bundle alignment.
12. 006G-L: pending/strict evidence validator and runtime controller.
13. 006G-M: contract, quick start, compatibility, release, and capability docs.
14. 006G-N: complete regression/security/build verification.

Lower-level tests pass before later work packages begin.

## Risks and alternatives

- FreeCAD quantity/property binding shapes may differ from fakes. Fail closed
  and narrow descriptors from observed 1.1.1 behavior.
- Some PartDesign Pad properties may vary by mode. Required descriptors may
  need focused reviewed narrowing, never reflection.
- An old opaque ID carries no explicit session ID. Any valid ID absent from
  current state is conservatively stale.
- Capabilities must change to report six tools. Explicit 0.8 versioning is the
  narrowest honest migration; hiding the tool from 0.7 discovery is rejected.
- Property callback timing may not precede all direct value observations. The
  adapter compares exact values in addition to generation revision.
- The final native registry is expected to remain well below the line bound.
  Compute and preserve that maximum honestly, while retaining shared encoder
  boundary proof; never add padded or fixture-only descriptors for size tests.

## Acceptance criteria

- exactly one new public tool and one internal method;
- only a frozen opaque object ID selects the object;
- no caller-selected property or dynamic reflection;
- exact lifecycle resolution and stale/delete/recreate/Stop isolation;
- GUI-thread-only proxy and property access;
- strict discriminated values and explicit quantity units;
- deterministic complete output or structured failure;
- at most two attempts and no recompute/polling/mutation;
- existing generation coordinator and prepared completion only;
- no commit on retry failure, timeout, Stop, conflict, schema/byte failure, or
  abandonment;
- top-level domain envelope and unchanged infrastructure envelope;
- exact 65,536-byte bridge line including newline and separate newline-free
  public structured-result ceiling;
- existing five tools remain present; health, active document, list objects,
  and dependencies retain frozen 0.7 contracts; capabilities advances through
  the explicit 0.8 output break while retaining input `{}`;
- capabilities, package, doctor, and alpha bundle honestly advance to 0.8.0;
- complete automated/security/staged/package gates pass;
- independent code review says `READY FOR REAL GUI SMOKE`;
- real FreeCAD fixtures, non-mutation, strict evidence, cleanup, and independent
  freeze review pass;
- final commit/tag exists with no push and no unrelated tracked changes.

## Definition of Done

006G is done only when implementation, tests, staged/package builds, real
FreeCAD runtime, strict evidence validator, sanitation, non-mutation,
independent plan/code/runtime reviews, milestone docs, final full gate, commit,
annotated tag, artifact provenance, and clean tracked state all pass.

## Rollback

Stop the bridge, restore the externally backed-up frozen add-on, remove the one
new operation/tool/module set and 0.8 packaging metadata, and reinstall the
frozen 0.7.1 bundle. No document, property, file, database, or identity
migration exists because 006G is read-only and session state is ephemeral.

## Deferred work

- 006H hierarchy/group and dependency-impact views;
- placement, geometry, topology, references, and provenance;
- caller-selected bounded views or pagination;
- mutation/transactions 006I+;
- CAD Skills integration and artifact/viewer sidecars;
- installer GUI, updater/uninstaller, human alpha study, and public launch.

No literal Work W-11 or W-12 artifact exists. The equivalent deferred W-04
items are the 006H hierarchy/group view and dependency-impact view.

## Decision log

| Date | Decision | Reason |
| --- | --- | --- |
| 2026-08-02 | Use W-04 only as advisory targeted-inspection input. | Its safety/product goals remain useful, while frozen repository contracts override stale tool and limit proposals. |
| 2026-08-02 | Add `cadforge_inspect_object` and `object.inspect`. | The Work tool does not exist; these names state one exact intent without renaming frozen tools. |
| 2026-08-02 | Request accepts only opaque object ID. | Prevents arbitrary property selection and approximate targeting. |
| 2026-08-02 | Add one strict discriminated result schema. | Frozen summaries cannot represent typed values or capability honestly. |
| 2026-08-02 | Use a static exact TypeId/property registry capped at 16. | Makes every FreeCAD read reviewable and bounded. |
| 2026-08-02 | Reuse current coordinator, observer, identity state, and prepared completion. | Avoids competing lifecycle truth and post-timeout state publication. |
| 2026-08-02 | No partial truncation or cursor. | Tiny static registry permits complete-or-error semantics. |
| 2026-08-02 | Advance product/discovery/new result to 0.8 while retaining the four unchanged operational 0.7 results. | Honest six-tool discovery with the smallest documented client migration. |
| 2026-08-15 | Resolve Review 01 H1 with a strict public string and explicit typed conversion. | Strict Pydantic does not accept the frozen dataclass directly from the documented wire string. |
| 2026-08-15 | Resolve Review 01 H2 by removing every fixture-only `CadForge*` descriptor. | Production support must describe useful native FreeCAD objects, not fabricated test properties. |
| 2026-08-15 | Resolve Review 01 H3 by narrowing production values to Boolean and Quantity and freezing exact APIs, ranges, display, nullability, encoded bounds, and `inspectable_only`. | Closed native descriptors are safer and implementable without guessed enum/string/numeric semantics. |
| 2026-08-15 | Resolve Review 01 H4 with an exact per-tool 0.7/0.8 input/data/result/error table. | Capabilities output necessarily changes while its input and four operational tools remain frozen. |
| 2026-08-15 | Resolve Review 01 H5 by making `targeted_object_inspection` a per-tool preflight, health-alignment, and existing doctor `versions.alignment` requirement. | Same-version old bridges must not be mistaken for a fully aligned 0.8 runtime. |
| 2026-08-15 | Resolve Review 01 M1 by separating newline-inclusive bridge bytes from newline-free public structured-result bytes. | A bounded all-or-error native registry needs computed-maximum evidence, not a fabricated near-limit fixture. |

Independent Plan Review 01 is preserved at
`docs/reviews/006g-targeted-object-property-inspection-plan-review-01.md` and
recommended `FIX PLAN BEFORE IMPLEMENTATION`. The rows above record each
planning resolution.

Fresh independent Plan Review 02 is preserved at
`docs/reviews/006g-targeted-object-property-inspection-plan-review-02.md`. It
verified all Review 01 remediation, found no remaining issue, marked all 28
criteria PASS, and returned `READY FOR IMPLEMENTATION`. The planning block is
therefore cleared; this is not a code or freeze approval.

## Independent-review checklist

- Is W-04 reconciled rather than copied?
- Is one new tool preferable to modifying a nonexistent Work tool?
- Can caller input reach any property source name or dynamic accessor?
- Are supported TypeIds, property types, values, units, and bounds exact?
- Are metadata-only and unsupported outcomes honest?
- Can old, foreign, deleted, recreated, Name-invalidated, or ambiguous IDs
  resolve or retarget?
- Does the resolver reuse one coordinator/observer without a second map?
- Are all proxy operations GUI-thread-only?
- Are two attempts, fingerprints, final revalidation, and error precedence
  total and bounded?
- Can timeout, Stop, conflict, schema/byte failure, or abandonment commit state?
- Does lock order remain completion then coordinator with no proxy work inside?
- Are domain/infrastructure envelopes separated and canonical?
- Is all-or-error handling compatible with the exact byte ceiling?
- Is the mixed 0.7 legacy/0.8 capabilities migration explicit and testable?
- Are doctor, add-on, distribution, bundle, and staged loader updates complete?
- Do fake, bridge, public, scope, security, package, runtime, non-mutation, and
  evidence tests cover every accepted invariant?
- Has geometry, placement, hierarchy, impact, mutation, CAD Skills, and public
  launch scope stayed deferred?
