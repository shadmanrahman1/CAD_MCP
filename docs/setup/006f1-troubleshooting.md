# CADForge 0.7.1 Setup Troubleshooting

Run `cadforge doctor --verbose` for bounded evidence or `cadforge doctor --format json` for an
automation-safe result. Doctor has no `--fix` option.

| Check | Likely cause | Safe response |
| --- | --- | --- |
| `freecad.discovery` | Missing, invalid, or ambiguous FreeCADCmd | Pass the exact trusted FreeCADCmd path or install validated FreeCAD 1.1.1. |
| `freecad.version` | Timeout, malformed runtime output, unsupported version | Verify the selected installation; do not substitute an arbitrary executable. |
| `freecad.runtime` | Unsupported or unknown embedded Python, Qt/PySide, or OCCT | Use the validated FreeCAD 1.1.1 runtime tuple for release evidence. |
| `addon.discovery` | Missing or more than one active copy | Close FreeCAD and review Mod roots manually; back up before replacement. |
| `addon.version` | Bridge or protocol declaration mismatch | Install the matching OpenCADBridge payload from one verified bundle. |
| `addon.integrity` | Partial, stale, unexpected, unreadable, or hash-mismatched payload | Recopy the complete verified payload; do not merge directories. |
| `addon.duplicates` | Backup, case variant, legacy copy, nested copy, or reparse alias | Move a confirmed backup outside every load root; do not delete an ambiguous directory. |
| `bridge.port` | Bridge stopped or unrelated listener | Start Bridge once, or use an isolated loopback port for the other process. |
| `bridge.authentication` | Missing, stale, or wrong ephemeral token | Obtain a fresh token from the current bridge session and keep it in process environment only. |
| `bridge.protocol` | Old add-on or unexpected listener | Align the installed payload with this bundle and restart the bridge. |
| `bridge.version` | Running bridge version differs from 0.1.0 | Restart the matching installed OpenCADBridge payload. |
| `mcp.package` | Package, Python, or MCP SDK is missing or unsupported | Use package 0.7.1 on Python 3.11 with MCP 1.28 or 1.29. |
| `mcp.entrypoint` | Wrong environment or partial installation | Reinstall the matching wheel into the intended Python 3.11 environment. |
| `mcp.startup` | Initialization, timeout, output contamination, or shutdown failure | Run `opencad-mcp` from the same environment and inspect stderr. |
| `mcp.discovery` | Public tool catalogue differs from the frozen five tools | Reinstall the matching package and inspect tool registration. |
| `versions.alignment` | Mixed source, wheel, add-on, bridge, or bundle versions | Use one bundle consistently. Editable development mode is reported separately. |
| `bundle.integrity` | Bad manifest, missing component, or SHA-256 mismatch | Reject the bundle and obtain or rebuild a verified archive. |

The bridge must remain at `127.0.0.1`; remote hosts are rejected. Doctor does not report tokens,
raw environment values, process command lines, or user CAD content. If Claude Code does not
launch, inspect that optional external client separately. Do not reinstall or repair Claude as a
CADForge diagnostic step.
