# Bridge Handshake v0.1.0

## Environment

- FreeCAD: 1.1.1
- FreeCAD Python: 3.11.14
- OCCT: 7.8.1
- Windows 11 x86_64
- MCP protocol: 0.1
- Bridge: 0.1.0

## Verified

- Staged add-on installation
- Real FreeCAD loader compatibility
- Workbench registration
- Start/Stop command registration
- Required authentication
- Loopback-only binding
- Duplicate Start safety
- Repeated Stop safety
- Stop to Start recovery
- Exactly one listener
- MCP connection-status response
- Runtime metadata validation
- No observed token leakage

## Evidence

- `tests/evidence/bridge-handshake/real-freecad-console-smoke.json`
- `tests/evidence/bridge-handshake/real-freecad-mcp-tool-smoke.json`
- `tests/evidence/bridge-handshake/mcp-get-connection-status.json`
- `tests/evidence/bridge-handshake/environment.json`

## Known Limitations

- Development bearer-token exchange through environment variables
- No CAD document inspection yet
- No CAD mutation tools
- GUI shutdown behavior tested only within the documented smoke scope
