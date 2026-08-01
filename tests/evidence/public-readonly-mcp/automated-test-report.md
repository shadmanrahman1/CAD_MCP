# 006F Automated Test Report

Status: PASS

Date: 2026-08-01

Working directory: `<repository>` (`F:\Skill_WORK\CODE\MCP` in this run)

Environment: locked `.venv`, Python 3.11.15, Pytest 9.1.1

## Baseline

- Ruff format/lint and Pyright: PASS.
- Pytest before implementation: 512 passed in 99.06 seconds.

## Final source gates

| Gate | Exact command | Result | Count/warnings | Duration |
| --- | --- | --- | --- | --- |
| Format | `.venv\Scripts\ruff.exe format --check .` | PASS | 84 files formatted; 0 warnings | 0.4 s |
| Lint | `.venv\Scripts\ruff.exe check .` | PASS | 0 findings; 0 warnings | 0.4 s |
| Type analysis | Set `VIRTUAL_ENV`/`PATH`, then `.venv\Scripts\pyright.exe` | PASS | 0 errors, warnings, or information messages | 9.5 s |
| Runtime-helper types | `.venv\Scripts\pyright.exe scripts\create_006f_smoke_document.py scripts\smoke_006f_public_mcp.py` | PASS | 0 errors, warnings, or information messages | 4.0 s |
| Full unit/integration/adversarial/state suite | `.venv\Scripts\pytest.exe -q -o cache_dir=.cache\pytest-006f` | PASS | 560 passed; 0 failed; 0 warnings | 98.72 s |
| 006F Bandit | `.venv\Scripts\bandit.exe -q <006F production and runtime-helper files>` | PASS | 0 findings | 0.9 s |
| Dependency audit | `.venv\Scripts\pip-audit.exe --local --skip-editable --cache-dir .cache\pip-audit` | PASS | No known vulnerabilities; editable project skipped | 25.7 s |
| Diff whitespace | `git diff --check` | PASS | 0 whitespace errors; Git emitted only expected LF/CRLF conversion notices | 0.3 s |

The focused Bandit file set was `server.py`, `public_contract.py`, `public_readonly.py`,
`bridge_client.py`, `exceptions.py`, and both 006F runtime helpers. A full-tree advisory run also
recorded nine pre-existing low-severity findings in frozen 006B-006E code and no medium/high
finding; those frozen files were not changed.

## Package and protocol gates

| Gate | Command/evidence | Result |
| --- | --- | --- |
| Build | Set repository-local `UV_CACHE_DIR`; `uv build --out-dir .cache\006f-package\final-source` | PASS in 2.9 s |
| Inventory | `tar -tf` on wheel and sdist | PASS: wheel 33 members, sdist 34, zero forbidden members |
| Content scan | Extract both archives; scan for absolute user/repository paths, CAD Skills, private-key markers, test CAD, credentials, caches, and virtual environments | PASS |
| Isolated install | `uv pip install --python .cache\006f-package\isolated\Scripts\python.exe --reinstall --no-deps <wheel>` | PASS: CADForge 0.7.0 with MCP SDK 1.29.0 |
| Installed startup | MCP SDK client launched isolated `opencad-mcp.exe`, listed tools, called health, and submitted mutation smuggling | PASS in 2.9 s: exact five tools, unavailable bridge health, structured `INVALID_REQUEST` |
| Source STDIO | `test_mcp_stdio_protocol.py` within the full suite | PASS: repeated requests and clean shutdown |

The pre-commit source artifacts were 47,647-byte wheel
`4A7F0050CAF37B42E965130F40E046108EF5F1EBE7195CBE01E394C54C077175` and 66,954-byte sdist
`4C84CB82D1B3C7AF39044A807A5F089659843D72877894A802856725A79C75DA`. They are verification
inputs only. The post-commit release artifacts and authoritative checksums are rebuilt and
recorded in `.cache/006f-release/artifact-manifest.json`.

## Runtime and clients

- Final real no-document capture: `2026-08-01T15:50:33.018243+00:00`; all three checks true.
- Final real active capture: `2026-08-01T15:50:44.244130+00:00`; all four checks and all three
  invariance comparisons true.
- Actual Codex live bridge smoke: PASS; exact five tools and all requested operations.
- Claude Code launcher: external `MODULE_NOT_FOUND` blocker; no real-client pass claimed.
- Cleanup: explicit bridge stop, responsive FreeCAD, clean GUI close, and zero listeners,
  FreeCAD processes, or credential controllers.

See `manual-test-report.md`, `client-compatibility.md`, `no-active-document.json`,
`active-document.json`, and `codex-active-client.md`.
