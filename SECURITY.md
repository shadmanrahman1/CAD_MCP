# Security Policy

## Supported Status

This repository is pre-alpha. Do not use it for safety-critical or manufacturing-release decisions.

## Security Principles

- Loopback-only local bridge by default once the FreeCAD bridge exists.
- No unrestricted shell access through MCP tools.
- No arbitrary Python execution in normal workflows.
- Workspace allowlists before file mutation tools are introduced.
- Structured schemas with unknown-field rejection.
- Secrets must stay local and must never be committed.

## Reporting

Open a private security report or contact the maintainers before publishing details for vulnerabilities that could affect user files, CAD data, or local execution.
