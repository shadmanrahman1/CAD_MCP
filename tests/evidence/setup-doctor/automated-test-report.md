# 006F.1 Automated Test Report

Date: 2026-08-02 (Asia/Dhaka). Repository commands ran from the repository root with
`scripts/dev-env.ps1`, project-local Python 3.11.15, and project-local caches on the `F:` drive.

| Command | Result | Count / warning | Duration | Evidence |
| --- | --- | --- | ---: | --- |
| `uv run pytest` before 006F.1 edits | PASS | 560 passed | 104.71 s | Frozen 006F console output and reconciliation record |
| `uv run python scripts/export_006f1_schemas.py` | PASS | Two schemas regenerated without drift | 0.50 s | `docs/contracts/006f1-*.schema.json` |
| `uv run ruff check .` | PASS | All checks passed | 0.16 s | Final pre-commit console output |
| `uv run ruff format --check .` | PASS | 111 files already formatted | 0.10 s | Final pre-commit console output |
| `uv run pyright` | PASS | 0 errors, 0 warnings, 0 information | 12.60 s | Final pre-commit console output |
| `uv run pytest` | PASS | 689 passed, 0 failed, 0 skipped | 106.95 s | Full unit, integration, adversarial, 006F, and 006F.1 suite |
| `uv run bandit -r apps packages scripts -q -ll` | PASS | 0 medium/high findings | 1.78 s | Final security gate console output |
| `uv run pip-audit` | PASS | No known vulnerabilities; local `opencad-forge` skipped because it is not on PyPI | 20.01 s | Final dependency audit console output |
| `.\scripts\build-freecad-addon.ps1` | PASS | Self-contained 32-file staged add-on | 0.27 s | `dist/freecad-addon/OpenCADBridge` |
| `uv build --out-dir .cache\006f1-package-gate` | PASS | One wheel and one sdist | 2.73 s | Project-local package gate |
| `uv run python scripts/build_alpha_bundle.py --allow-dirty` | PASS | Pre-commit directory, ZIP, manifest, and checksums | 3.84 s | `release/cadforge-alpha-0.7.1*`; final build runs clean after commit |
| `uv run python scripts/capture_006f1_bridge_stopped.py` | PASS | Human + JSON doctor; exit 2; stopped state classified | 10.69 s | `bridge-stopped.json` |
| `uv run python scripts/smoke_006f1_isolated_scenarios.py` | PASS | Port, credential, auth, protocol, duplicate, staged mismatch, no mutation | 3.04 s | `isolated-scenarios.json` |
| `uv run python scripts/smoke_006f1_bundle_install.py` | PASS | Clean extract, wheel install, five tools, doctor, cleanup | 13.34 s | `bundle-fresh-install.json` |
| `.\scripts\run_006f1_runtime_controller.ps1 -FreeCadPath <verified FreeCAD.exe> -BundleManifest release\cadforge-alpha-0.7.1\manifest.json` | PASS | Owned hidden FreeCAD, GUI-thread bridge lifecycle, read-only handshake, autonomous cleanup | 16.92 s | `bridge-running.json`; `cleanup.json` |
| `uv run python scripts/smoke_006f1_codex_client.py --codex <verified codex.exe> --wheel <built wheel>` | PASS | Real health/capabilities calls; exactly five read-only tools | 24.16 s | `codex-client.json`; `external-clients.md` |
| `claude.cmd --version` | EXTERNAL BLOCKER | `MODULE_NOT_FOUND` for the external Claude Code JavaScript entry point | 0.26 s | `external-clients.md`; no Claude pass claimed |

The full suite includes deterministic double-build bundle coverage, archive path/case/symlink
guards, manifest/hash verification, fresh installation, exact-tool discovery, process bounds,
credential sanitation, and autonomous controller ownership/cleanup tests. The final bundle is
rebuilt without `--allow-dirty` after the milestone commit and receives a second release-critical
verification before tagging.

No test used a user CAD document. Temporary add-on, listener, mismatch, extraction, Python,
FreeCAD-profile, and credential fixtures were removed. Runtime traffic sent only
`bridge.handshake`; no CAD-document method was sent.
