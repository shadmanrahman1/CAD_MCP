# CADForge 0.8.0 Setup Troubleshooting

If `versions.alignment` reports a targeted-inspection capability mismatch while bridge version
0.1.0 matches, close FreeCAD, reinstall the bundled 0.8.0 OpenCADBridge payload, and restart it.
Do not copy only selected Python files into a running add-on.

If `cadforge_inspect_object` returns `STALE_OBJECT_ID`, list objects again. Delete/recreate,
internal Name change, document close, bridge Stop/Start, and generation replacement invalidate
old references. Label-only changes do not.

`OPERATION_UNAVAILABLE` for an object can mean its exact TypeId is outside the native registry,
a required native property is absent, or a value failed a closed unit/range check. This is not a
request to add arbitrary property access. Check `cadforge_capabilities` and the 006G contract.

Never paste credentials, local paths, raw exceptions, or FreeCAD proxy representations into an
issue or evidence file.
