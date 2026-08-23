# CADForge Targeted Object Inspection Contract 0.8

Contract version: `cadforge-read-only/0.8` for capability discovery and targeted inspection.

## Public surface

The public MCP surface contains exactly six read-only tools:

1. `cadforge_health`
2. `cadforge_capabilities`
3. `cadforge_active_document`
4. `cadforge_list_objects`
5. `cadforge_dependencies`
6. `cadforge_inspect_object`

Health, active-document, object-listing, and dependency results retain their complete 0.7
schemas. Capabilities and targeted inspection use `cadforge.tool-result/0.8` and
`cadforge.error/0.8`. Capabilities input remains exactly `{}`.

## Request and selection

`cadforge_inspect_object` accepts exactly:

```json
{"object_ref":"obj_AAAAAAAAAAAAAAAAAAAAAA"}
```

The value must match `^obj_[A-Za-z0-9_-]{22}$`. Name, Label, index, property name, selector,
path, expression, or Python identity is never accepted. The opaque ID must have been issued by
the current bridge generation and must still identify one live member of the active document.

## Typed result

The internal schema is `targeted-object-inspection/0.1`. The public result mirrors it with
`document_ref`, `object_ref`, `snapshot_ref`, and `identity_session_ref`. Property entries are
sorted by stable `property_id`, complete, untruncated, read-only, and discriminated as either:

- `{"kind":"boolean","value":true|false}`; or
- `{"kind":"quantity","number":<finite float>,"unit":"mm"|"deg","display":"..."}`.

Quantity display is canonical `.15g` ASCII text plus the unit. Length is closed to
`[0, 1e9] mm`; angle is closed to `[0, 360] deg`. No generic JSON or fallback serialization is
available.

## Native registry

- `Part::Box`: Height, Length, Width as millimetres.
- `Part::Cylinder`: Angle in degrees; Height and Radius in millimetres.
- `PartDesign::Pad`: Length in millimetres; Midplane and Reversed as Boolean.
- `PartDesign::Body`, `Sketcher::SketchObject`, `App::DocumentObjectGroup`: metadata-only.

`App::Feature`, `App::FeaturePython`, aliases, dynamic proxy families, and unknown TypeIds are
unsupported. The registry is immutable and its property API arguments are server constants.

## Capture and bounds

All FreeCAD proxy reads occur on the GUI thread. Capture compares identity, active membership,
metadata, exact typed values, lifecycle epochs, and generation revision before and after reads.
It retries at most once. Stable success commits one fresh snapshot through prepared completion;
failure, timeout, Stop, abandonment, schema failure, or byte failure commits nothing.

The bridge canonical JSON line is at most 65,536 UTF-8 bytes including its newline. The public
aliased structured result is separately at most 65,536 bytes without a newline. The final native
registry is materially below both limits; shared encoders retain exact 65,536/65,537 tests.

## Compatibility and errors

Bridge version 0.1.0 and protocol 0.1 remain additive and capability-negotiated. Inspection
requires the handshake capability `targeted_object_inspection`. An old same-version bridge may
still serve the four legacy document tools, but inspection is unavailable, public health
degrades `package_bridge_alignment`, and doctor `versions.alignment` is non-healthy.

No-active-document and stale-object outcomes are explicit. Unsupported native types, missing
required properties, unsafe values, and unstable captures fail closed with sanitized codes.
Credentials, exception text, paths, reprs, and raw FreeCAD values never enter public errors.
