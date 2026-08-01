# 006F Real FreeCAD Public MCP Report

Status: PASS (Claude Code executable blocker documented separately)

Date: 2026-08-01

Starting commit: `a5f2c89815759eb96ff6b2a35008319362d68b2e`

## Environment and fixture

The real GUI runtime was FreeCAD 1.1.1 on Windows 11 build 26200 with FreeCAD Python 3.11.14,
Qt/PySide 6.8.3, OCCT 7.8.1, bridge 0.1.0, protocol 0.1, MCP SDK 1.28.1, and CADForge 0.7.0.
The installed add-on's 32 source files had zero SHA-256 mismatches against a fresh staged build.
The only document was an ignored, disposable four-object fixture under `<repository>/.cache`.
See `environment.json`.

The credential was generated with `RandomNumberGenerator.Create().GetBytes(...)`, remained only
in the credential-owning controller and child environments, and was never printed or persisted.
The bridge listened only on `127.0.0.1:9787`.

## Commands and actions

Working directory for repository commands: `F:\Skill_WORK\CODE\MCP`.

```powershell
$env:OPENCAD_006F_FIXTURE_PATH = "<repository>/.cache/006f-runtime/006f-public-smoke.FCStd"
"exec(compile(open(<fixture-helper>).read(), <fixture-helper>, 'exec')); exit()" |
    G:\FREECAD\bin\FreeCADCmd.exe -c

# Human-supervised GUI boundary in the credential-inheriting FreeCAD process:
# View -> Workbench -> OpenCAD Bridge; OpenCAD -> Start Bridge

.venv\Scripts\python.exe scripts\smoke_006f_public_mcp.py `
    --phase no-active --server .venv\Scripts\opencad-mcp.exe `
    --output tests\evidence\public-readonly-mcp\no-active-document.json

G:\FREECAD\bin\FreeCAD.exe --single-instance `
    "<repository>/.cache/006f-runtime/006f-public-smoke.FCStd"

.venv\Scripts\python.exe scripts\smoke_006f_public_mcp.py `
    --phase active --server .venv\Scripts\opencad-mcp.exe `
    --output tests\evidence\public-readonly-mcp\active-document.json

codex.exe exec --ephemeral --ignore-user-config --sandbox read-only `
    <ephemeral cadforge MCP overrides> <read-only smoke prompt>

# Human-supervised cleanup boundary: OpenCAD -> Stop Bridge
```

## Results

| Scenario | Result | Evidence |
| --- | --- | --- |
| FreeCAD supported runtime and installed add-on parity | PASS | `environment.json` |
| Bridge start, loopback listener, authentication, protocol | PASS | Controller output; `no-active-document.json` |
| No active document | PASS; health overall healthy with active-document layer unavailable; three typed `NO_ACTIVE_DOCUMENT` errors | `no-active-document.json` |
| Authentication failure | PASS; sanitized `BRIDGE_AUTHENTICATION_FAILED`, no credential echo | `no-active-document.json` |
| Mutation/command smuggling | PASS; unknown `command` field returned sanitized `INVALID_REQUEST` | `no-active-document.json` |
| Active snapshot | PASS; four objects, unmodified document | `active-document.json` |
| Pagination | PASS; two pages of two without duplicate or missing stable objects | `active-document.json` |
| Direct dependency graph | PASS; four nodes, four deterministic direct edges, depth 1, no omissions | `active-document.json` |
| Capabilities/discovery | PASS; exact five public tools, all available and read-only | `active-document.json`; `codex-active-client.md` |
| Repeated requests | PASS; ten additional health calls | `active-document.json` |
| Passive invariance | PASS for active snapshot, first object page, and full dependency graph | `non-mutation-before.json`; `non-mutation-after.json` |
| Protocol mismatch | PASS in typed fake-socket/STDIO regression; live bridge was not reconfigured unsafely | `test_public_bridge_client.py`; `test_public_readonly_tools.py` |
| Actual Codex client | PASS | `codex-active-client.md`; `client-compatibility.md` |
| Actual Claude Code client | BLOCKED by broken external launcher; no pass claimed | `client-compatibility.md` |
| Stop, responsiveness, cleanup | PASS; responsive before close; zero listener, FreeCAD, and controller processes | Controller output and final process audit |

## Acceptance matrix

| Area | Status | Evidence and notes |
| --- | --- | --- |
| Public discovery | PASS | Exact-five discovery in STDIO tests and both runtime JSON files |
| Active document | PASS | Typed active and no-active runtime phases |
| Object listing | PASS | Deterministic signed pagination tests and real two-page result |
| Dependency graph | PASS | Cycle/self-edge/duplicate/bounds tests and real four-edge graph |
| Capabilities | PASS | Machine-readable real result and actual Codex report |
| Health | PASS | Eight independent layers; no-document layer unavailable without poisoning overall health |
| Bridge client | PASS | Typed allowlist, auth, deadlines, byte ceiling, version/correlation validation tests |
| Errors | PASS | Stable safe translations and real auth/no-document/invalid-request outcomes |
| Read-only guarantee | PASS | Fake command spies plus real before/after invariance evidence |
| Adversarial security | PASS | Smuggling, cursors, duplicate JSON, response mismatch/size, Bandit, and audit gates |
| Codex compatibility | PASS | Actual Codex 0.146.0-alpha.3.1 live bridge smoke |
| Claude compatibility | PASS WITH EXTERNAL BLOCKER | Real launcher attempted; precise missing-module blocker; SDK harness fallback passed |
| Packaging | PASS | Clean wheel/sdist, inspected inventories, isolated installed STDIO startup |
| Runtime | PASS | Real FreeCAD 1.1.1 GUI and bridge smoke |
| Documentation | PASS | Contract, setup, milestone, review, evidence, and manifest synchronized at freeze |
| Cleanup | PASS | Explicit bridge stop, responsive GUI, clean close, zero residual processes/listeners |

The actual Codex warning that PowerShell shell snapshots are unsupported affected neither MCP use
nor protocol output. No security, compatibility, packaging, or deprecation warning remained
uninvestigated.
