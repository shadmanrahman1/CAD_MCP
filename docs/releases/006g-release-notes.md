# CADForge 0.8.0 Release Notes

006G adds `cadforge_inspect_object`, a sixth bounded read-only MCP tool, and the additive internal
method `object.inspect`. It targets only current opaque object IDs and returns typed Boolean or
canonical length/angle values from an immutable native-property registry.

The product, capability discovery, doctor schema, and alpha bundle advance to 0.8.0. The four
unchanged operational tools retain their 0.7 result/error contracts. Bridge 0.1.0 and protocol
0.1 remain unchanged and negotiate targeted inspection through an explicit handshake
capability.

There is still no mutation, arbitrary Python, arbitrary property selection, geometry, placement,
hierarchy, semantic relationship, import, export, remote bridge, telemetry, updater, or full
installer.
