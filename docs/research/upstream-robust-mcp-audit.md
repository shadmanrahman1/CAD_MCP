# Upstream Audit: spkane/freecad-addon-robust-mcp-server

Repository: `https://github.com/spkane/freecad-addon-robust-mcp-server`
Audited clone: `F:\Skill_WORK\CODE\MCP_RESEARCH\freecad-addon-robust-mcp-server`
Commit: `d9a37118a8331e8739ad45fd97d027437984296f`
License: MIT for code; separate icon license file present

## Summary

This project is a mature FreeCAD MCP implementation with many tools, multiple bridge modes, documentation, tests, CI, and FreeCAD add-on packaging. It is valuable for understanding connection modes, Windows/macOS embedded-mode constraints, add-on lifecycle cleanup, and test organization. Its scope is intentionally far broader than OpenCAD Forge Issue 003, so it should remain an audit input rather than a dependency or source-copy target.

## MCP Transport

- MCP server supports STDIO and an HTTP transport setting.
- FreeCAD bridge modes include embedded, XML-RPC, and JSON-RPC socket.
- README recommends XML-RPC for all platforms and notes embedded mode is Linux-only due to ABI/runtime issues.

## FreeCAD-Side Server

- Add-on lives under `freecad/RobustMCPBridge`.
- Bridge can expose XML-RPC and JSON-RPC socket ports.
- Add-on includes UI commands, preferences, start/stop controls, and status display.

## GUI/Main-Thread Handling

- Uses queue-based execution for thread safety.
- GUI mode uses Qt timers; headless mode uses a background queue processing loop.
- The code contains explicit cleanup around Qt timers and shutdown to avoid FreeCAD/PySide finalization crashes.
- OpenCAD Forge should carry forward the design concern, but keep the implementation smaller.

## Connection Lifecycle

- Client bridge implements connect, disconnect, ping, status, and reconnection-style behavior.
- Socket bridge protects concurrent request writes with an async lock.
- XML-RPC server has a timeout on request handling to allow shutdown checks.

## Schemas

- Uses Pydantic for configuration and typed bridge models in the MCP layer.
- The FreeCAD socket protocol is JSON-RPC-like, but the first OpenCAD protocol should use our own versioned envelope with per-session authentication.

## Error Handling

- Distinguishes connection errors, timeout errors, JSON decode errors, and JSON-RPC method errors.
- Tests cover several bridge and tool cases.
- OpenCAD Forge should use smaller, explicit error codes for the handshake milestone.

## Arbitrary-Code Exposure

- Exposes `execute_python`, macro tools, document creation, object operations, import/export, and more than 150 tools.
- This is useful for later risk analysis, but all execution and modelling features are outside Issue 003.

## File Access

- Includes macro read/write, import/export, screenshots, and document file operations.
- OpenCAD Forge Issue 003 should expose none of these methods.

## Tests

- Has unit, integration, GUI-mode, headless-mode, thread-safety, shutdown, just-command, and documentation-related tests.
- Good pattern: fake or mocked bridge tests for automated CI, with real FreeCAD integration separated.

## Packaging

- Uses `pyproject.toml`, `uv.lock`, `just`, Docker, MkDocs, CI workflows, and FreeCAD package metadata.
- Contains add-on packaging artifacts and installation guidance.

## License Obligations

- Code is MIT licensed with copyright notice.
- Icon assets have a separate license file.
- No source code will be copied for this milestone.

## Recommendation

- Reuse as research only.
- Independently reimplement: lifecycle concepts, separate fake bridge tests, timeout/reconnect cases, and manual FreeCAD smoke-test procedure.
- Do not adopt the large tool surface, embedded mode, dashboard/docs tooling, macro execution, or file-access tools.
