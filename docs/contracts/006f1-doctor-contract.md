# CADForge Doctor Contract 0.7.1

`cadforge doctor` is a local, telemetry-free, diagnostic-only command. It never repairs setup,
starts or stops FreeCAD, changes client configuration, installs packages, moves add-ons, or
touches a CAD document.

## CLI

```text
cadforge doctor [--format human|json] [--verbose] [--strict]
                [--freecad FREECADCMD] [--addon-root MOD_DIRECTORY]
                [--bundle-manifest MANIFEST] [--timeout SECONDS]
```

The timeout range is 0.1 through 10 seconds. Unknown options, unknown commands, malformed values,
and arbitrary command/script arguments are rejected. `--strict` promotes an otherwise usable
warning result to exit 2. It does not change any check or perform a repair.

## Frozen checks

Checks always appear in this order:

1. `system.platform`
2. `freecad.discovery`
3. `freecad.version`
4. `freecad.runtime`
5. `addon.discovery`
6. `addon.version`
7. `addon.integrity`
8. `addon.duplicates`
9. `bridge.endpoint`
10. `bridge.port`
11. `bridge.authentication`
12. `bridge.protocol`
13. `bridge.version`
14. `mcp.package`
15. `mcp.entrypoint`
16. `mcp.startup`
17. `mcp.discovery`
18. `versions.alignment`
19. `bundle.integrity`

Each result contains `check_id`, `component`, `status`, `severity`, `summary`, bounded `observed`
and `expected` text, at most eight evidence strings, remediation, duration in milliseconds,
retryability, and whether user action is required. Unknown fields are rejected.

Statuses are `healthy`, `warning`, `failed`, `blocked`, and `not_applicable`. Severities are
`info`, `warning`, `error`, and `critical`. Overall status is the highest operational state in
the order failed, blocked, warning, healthy.

Exit codes are stable:

| Code | Meaning |
| ---: | --- |
| 0 | Setup usable; all applicable checks healthy. |
| 1 | Setup usable with warnings. |
| 2 | Setup not usable, or `--strict` promoted a warning. |
| 64 | CLI usage error. |
| 70 | Sanitized internal failure. |

## JSON

`--format json` writes exactly one `cadforge.doctor/0.7.1` object to stdout. Human diagnostics
and subprocess output cannot contaminate JSON stdout. Values come from the same strict
`DoctorReport` used by human output. Output ordering is deterministic; run ID, timestamp, and
measured durations are observations and can differ between runs.

Text is single-line and capped at 512 characters. Evidence is capped at eight items. Candidate,
file, manifest, response, environment-value, subprocess-output, and timeout bounds are enforced.
Tokens, environment dumps, user documents, raw stack traces, full process command lines, and
arbitrary file content are never returned.

## Compatibility and alignment

FreeCAD 1.1.1 is validated. Other well-formed 1.1.x versions are supported but unvalidated;
older, newer-minor, malformed, and unknown versions are not claimed compatible. Runtime metadata
includes build ID, embedded Python, Qt, PySide, and OCCT when safely probed.

Alignment compares product distribution 0.7.1, bridge/add-on 0.1.0, protocol 0.1, running bridge,
bundle version and commit, required add-on files, and source/install hashes where source is
available. Editable installation is identified separately and is a warning rather than a false
version mismatch.

## Discovery and bridge policy

FreeCAD discovery is bounded and ranked: explicit option, approved environment override, strict
stored CADForge configuration, registry uninstall metadata, standard install locations, then
PATH. It never recursively scans a drive. Before the trusted `FreeCADCmd` probe, a candidate must
be a bounded regular non-reparse x86_64 PE with a static FreeCAD product marker. Reparse
candidates, unsafe aliases, excessive output, timeouts, and malformed or duplicate JSON are
rejected.

The approved environment override is `CADFORGE_FREECAD_CMD`. The optional stored configuration is
the closed-world JSON object below at `%APPDATA%\CADForge\config.json`; doctor reads but never
creates or edits it:

```json
{"freecad_cmd":"<absolute path to FreeCADCmd.exe>"}
```

Duplicate keys, unknown fields, links, oversized content, and invalid candidates are ignored
safely. `CADFORGE_FREECAD_ADDON_BACKUP_ROOT` may point to one explicit external backup directory
for harmless-backup classification; doctor scans only its immediate bounded entries.

OpenCADBridge inspection reads declarative constants and hashes the exact staged file inventory;
it never imports a discovered Python module. Duplicate and backup classification is bounded to
load-root entries, one nested level, and an optional explicit external backup root. It never
deletes or renames anything.

The bridge endpoint must be `127.0.0.1`. Doctor uses only the existing typed read-only handshake,
with bounded connection and response limits. It distinguishes no listener, credential unavailable,
authentication failure, malformed/unrelated listener, protocol mismatch, version mismatch, and a
compatible authenticated bridge. Credentials are never printed or logged.
