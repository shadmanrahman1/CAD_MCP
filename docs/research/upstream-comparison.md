# Upstream Comparison and ADR Recommendation

## Comparison Matrix

| Area | neka-nat/freecad-mcp | spkane/freecad-addon-robust-mcp-server | OpenCAD Forge Decision |
| --- | --- | --- | --- |
| Audited commit | `22a7d7b2c881779c0770029e4532be1e85c87ea1` | `d9a37118a8331e8739ad45fd97d027437984296f` | Record exact research inputs. |
| License | MIT | MIT code, separate icon license | Do not copy code; preserve notices if future reuse occurs. |
| MCP transport | STDIO MCP server | STDIO and HTTP setting | Start with STDIO MCP only. |
| FreeCAD transport | XML-RPC on port `9875` | XML-RPC and JSON-RPC socket | Use a small newline-delimited JSON loopback RPC for Issue 003. |
| Binding | Local by default, optional remote mode | Host configurable, commonly localhost | Bind only `127.0.0.1`; no remote mode. |
| Authentication | No per-session token observed in the audited handshake path | No per-session token observed in the audited socket/XML-RPC bridge path | Require per-session token in every request. |
| Protocol versioning | No strict OpenCAD-style envelope | JSON-RPC style, no OpenCAD envelope | Define `protocol_version: "0.1"` in every envelope. |
| GUI-thread safety | Queue plus Qt wake signal | Queue plus Qt timer/headless loop | Independently implement a minimal queue abstraction. |
| Tool surface | Broad CAD tools plus arbitrary Python | 150+ tools plus arbitrary Python/macros/files | Only `health_check` and `get_connection_status`. |
| Error model | Success/error dictionaries | Exceptions and JSON-RPC errors | Strict structured error codes. |
| Tests | Limited from audited tree | Large unit/integration suite | Fake bridge automated tests; manual FreeCAD smoke test. |
| Packaging | Python package plus add-on copy | Python package, FreeCAD add-on, Docker/docs | Keep packaging simple until bridge is proven. |

## Reuse, Wrap, Reimplement

Reuse:

- Documentation-level lessons only.
- Manual setup patterns for FreeCAD add-on installation.
- The idea that real FreeCAD integration tests should be separated from fake bridge CI tests.

Wrap:

- Nothing in Issue 003. Wrapping either project would inherit too much tool surface and arbitrary-code exposure.

Independently reimplement:

- Timeout-aware bridge client.
- Main-thread-safe queue abstraction.
- Start/stop/reconnect behavior.
- Structured status response.
- Manual smoke-test procedure.

Avoid:

- Arbitrary Python execution.
- Remote binding.
- Import/export, screenshot, macro, and filesystem tools.
- Large CAD operation surface before handshake and read-only inspection are stable.

## ADR Recommendation

Adopt a separate-process architecture:

```text
Codex/MCP client
    -> STDIO
OpenCAD MCP server
    -> authenticated 127.0.0.1 RPC
FreeCAD addon bridge
    -> cached runtime snapshot collected by FreeCAD GUI command
FreeCAD GUI/main thread
```

The bridge should be intentionally narrow for Issue 003. It should only answer authenticated handshake/status requests, with no CAD modelling, arbitrary code, shell, filesystem, dashboard, graph, or database behavior.
