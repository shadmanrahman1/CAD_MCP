# G-02 Real Table Generation Runbook

Reproduces the frozen G-02 evidence end to end on Windows x64. FreeCAD is NOT
required and must not be running for generation; no GPU or LLM dependency
exists.

## Prerequisites

- Repository checkout with the G-02 milestone (tag `generation-backend-v0.1.0`).
- A local build123d-mcp environment built from the audited pin
  `af2abe9a11831bb37fba5bb99577d7435f7194f3`
  (`uv venv <root>` then `uv pip install --python <venv> <clone of the pin>`).
  The evaluation root `F:\Skill_WORK\CODE\external\cad-generation\.spike-venv`
  satisfies this.
- Network access only for the initial dependency installation and pip-audit;
  generation itself is fully local over stdio.

## Command

```text
superseded: use scripts/run_g03_verification_smoke.py (same flags; covers table default/alternate, bracket positive/negative, repeats) ^
  --sidecar  F:\Skill_WORK\CODE\external\cad-generation\.spike-venv\Scripts\build123d-mcp.exe ^
  --workspace C:\Users\<you>\AppData\Local\Temp\opencode\g02-smoke-ws ^
  --output   tests\evidence\generation-backend\g02-smoke.json
```

Set `PYTHONPATH` to `packages/generation;packages/designspec;packages/protocol`
when running from a source tree so the script never imports a stale installed
wheel.

## What it does

1. Starts ONE owned sidecar process (`--in-process --exec-timeout 90`) with
   its working directory pinned to the workspace root.
2. Performs the MCP initialize handshake, warms the kernel (~3-4 s), and runs
   eleven generations through one lifecycle: ten default tables plus one
   second parameter set (1400 x 800 x 760, top 25).
3. For every run it executes the parameter-first recipe source, measures the
   named parts via the backend, applies the strict tolerance checks
   (1e-6 mm dimensions; analytic volume equality), exports STEP and STL into
   `artifacts/` by absolute confined paths, validates the gate, and writes a
   hash-consistent manifest under `manifests/`.
4. Records sanitized runtime evidence (relative paths only) and terminates
   the process tree, asserting liveness false afterwards.

## Expected result

`G02_SMOKE PASS runs=11`, per-run generation roughly three to six seconds on
a desktop CPU, overall bounding box exactly equal to the requested length,
width, and height within 1e-6 mm, four semantic legs, top thickness exact,
backend validity true with `mesh_check=exact` recorded, and zero surviving
sidecar processes afterwards.

## Known honest warnings

Upstream's validity gate reports that the table compound contains disjoint
solid bodies and suggests fusing; CADForge records this warning verbatim in
every validation summary rather than hiding it. STEP files embed timestamps
and are not byte-deterministic between runs; STL output is deterministic.
