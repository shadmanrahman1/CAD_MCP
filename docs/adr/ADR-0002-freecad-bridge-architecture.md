# ADR-0002: FreeCAD Bridge Architecture

## Status

Accepted

Validated against FreeCAD 1.1.1 on Windows 11 x86_64.

## Context

OpenCAD Forge needs to connect Codex/MCP clients to a running FreeCAD process without exposing arbitrary code execution or modelling tools before the connection layer is reliable. Upstream audits show that broad tool surfaces and Python execution are common in existing projects, but this milestone is intentionally limited to an authenticated handshake.

## Decision

Use a separated local architecture:

```text
Codex/MCP client
    -> STDIO
OpenCAD MCP server
    -> authenticated loopback RPC
FreeCAD addon bridge
    -> cached runtime snapshot collected by FreeCAD GUI command
FreeCAD GUI/main thread
```

The first bridge protocol operation is `bridge.handshake`, surfaced to MCP clients as `get_connection_status`.

## Why MCP Server and FreeCAD Add-On Are Separate Processes

FreeCAD has its own Python runtime, GUI event loop, module paths, and lifecycle. Running the MCP server as a separate process keeps model/client traffic isolated from FreeCAD GUI state and lets the server fail or restart without taking down FreeCAD. The add-on command collects runtime metadata on the FreeCAD side before starting the bridge; socket handler threads only return that immutable snapshot.

## Why Only `127.0.0.1`

The first release is local-only. Binding to `127.0.0.1` avoids accidental LAN exposure and keeps authentication scoped to a same-machine bridge. Remote access, firewall policy, TLS, and organization controls are out of scope for Issue 003.

## Why Per-Session Token

Any local process can attempt to connect to a loopback port. A per-session token ensures the MCP server and FreeCAD add-on have an explicit shared secret for the current bridge session. Token comparison should use constant-time comparison where practical, and logs must never include the full token.

## Why Arbitrary Python Is Forbidden

Arbitrary Python execution can mutate CAD documents, read or write files, run imports, inspect secrets, and bypass future CAD-IR validation. It also makes it impossible to prove that the handshake milestone is only a handshake. This release exposes no Python, shell, filesystem, modelling, save/export, screenshot, or macro methods.

## Why Bridge Domain Logic Is Excluded

The bridge is an adapter boundary, not the CAD brain. Keeping domain logic out of the bridge prevents FreeCAD-specific code from absorbing planning, validation, transactions, memory, or manufacturing checks. Future CAD behavior should live behind typed tools and validation layers.

## Why Protocol Versioning Is Required

Bridge and MCP server versions can drift independently. Every request and response includes `protocol_version` so incompatible clients fail safely with a structured error instead of producing ambiguous behavior.

## Consequences

- Issue 003 can be tested with a fake bridge without FreeCAD installed.
- Real FreeCAD testing remains manual/local until the bridge is stable.
- The initial protocol is deliberately small but has room for future read-only inspection.
- We reject upstream-compatible broad tool surfaces in favor of a narrow, verifiable protocol.
