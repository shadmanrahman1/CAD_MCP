# Upstream Audit: neka-nat/freecad-mcp

Repository: `https://github.com/neka-nat/freecad-mcp`
Audited clone: `F:\Skill_WORK\CODE\MCP_RESEARCH\freecad-mcp`
Commit: `22a7d7b2c881779c0770029e4532be1e85c87ea1`
License: MIT

## Summary

This project is a compact FreeCAD MCP implementation with a Python MCP server and a FreeCAD add-on that exposes an XML-RPC server. It is useful as an architecture reference for a separate MCP process plus FreeCAD add-on process, GUI-thread dispatch, and timeout handling. It is not suitable to copy or directly wrap for OpenCAD Forge Phase 1 because it exposes broad modelling operations and arbitrary Python execution.

## MCP Transport

- Uses a local MCP server launched through `uvx` or `uv run`.
- The MCP server communicates with the FreeCAD add-on over XML-RPC, default port `9875`.
- MCP client configuration is host configurable.

## FreeCAD-Side Server

- The add-on lives under `addon/FreeCADMCP`.
- FreeCAD exposes methods through an XML-RPC server.
- The server can run manually from a FreeCAD workbench command and can auto-start through saved add-on settings.

## GUI/Main-Thread Handling

- Strong lesson: GUI and document operations are queued back to the FreeCAD GUI thread.
- The dispatch layer uses per-call response queues, a Qt wake signal, a fallback heartbeat, timeout handling, and shutdown sentinel logic.
- This is worth independently reimplementing as a minimal command queue, but not copying.

## Connection Lifecycle

- Client uses a timeout-capable XML-RPC transport because the default Python XML-RPC transport can hang.
- Server start/stop is handled inside the add-on.
- Remote binding is optional in the upstream project; OpenCAD Forge should not adopt that option in this milestone.

## Schemas

- RPC payloads are mostly method-specific Python dictionaries.
- There is no versioned project-level protocol envelope with strict schema rejection comparable to the desired OpenCAD protocol.

## Error Handling

- FreeCAD-side handlers generally return success/error dictionaries.
- GUI dispatch converts exceptions and timeouts into response dictionaries.
- OpenCAD Forge should keep the structured error idea but define a stricter error taxonomy.

## Arbitrary-Code Exposure

- Exposes `execute_code` and `execute_code_async`.
- This is explicitly out of scope for OpenCAD Forge's first release and should remain prohibited.

## File Access

- Includes screenshot temp-file handling, part library insertion, reload, and other file-adjacent behavior.
- OpenCAD Forge Issue 003 should expose no filesystem methods.

## Tests

- The audited tree did not show a broad test suite in the same style as the robust upstream project.
- Important behaviors such as GUI dispatch, timeout, and remote binding need our own regression tests.

## Packaging

- Python package uses `pyproject.toml` and `uv.lock`.
- FreeCAD add-on files are copied manually into the FreeCAD Mod directory.

## License Obligations

- MIT license allows reuse with attribution and license preservation.
- For this milestone we will not copy source code. If future code reuse is considered, preserve copyright and MIT notice in `THIRD_PARTY_NOTICES.md`.

## Recommendation

- Reuse as research only.
- Independently reimplement the queue concept, timeout-aware client behavior, and separate-process shape.
- Do not adopt arbitrary Python execution, screenshot tools, broad modelling tools, or remote binding.
