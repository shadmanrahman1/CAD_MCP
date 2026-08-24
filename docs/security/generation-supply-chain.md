# Generation Track Supply Chain

Status: G-00 audit record, 2026-08-24. This document pins the external
components the generation track consumes, their licenses, the execution
boundary, and the policies that keep them auditable.

## Exact pins (evaluation clones)

Clones live under `F:\Skill_WORK\CODE\external\cad-generation` (outside this
repository, never tracked by CADForge Git). Each was cloned with `--depth 1`
on 2026-08-24; the recorded SHA is the evaluated revision.

| Upstream | Slug | Pin | License |
| --- | --- | --- | --- |
| build123d | gumyr/build123d | `2851b011901c5603eace947f411ebda9191b739c` (@dev) | Apache-2.0 |
| bd_warehouse | gumyr/bd_warehouse | `9d0dc942cd08217552bd6553f88e929f8a3115bb` (@main) | Apache-2.0 |
| build123d-mcp | pzfreo/build123d-mcp | `af2abe9a11831bb37fba5bb99577d7435f7194f3` (@main) | Apache-2.0 |
| text-to-cad (CAD Skills) | earthtojake/text-to-cad | `0b40b5ebd70fdc8d97d8d3b4ad656da375d9c52e` (@main) | MIT (Thompson Labs LLC) |
| Cadless | cadlesslab/Cadless | `5f1b7751e1df463b2783887dd77f3a0c027ce756` (@main) | MIT (InnoLingua Inc.) |
| agentcad | jdilla1277/agentcad | `7e3a41dac23b5584a796b7a1d7d1667344c9a6af` (@main) | Apache-2.0 |
| AgentCAD | n3r/AgentCAD | `865b7ca7f1b88b1c503fd5d56e061864ca7c6c38` (@main) | Apache-2.0 |
| three-cad-viewer | bernhard-42/three-cad-viewer | `7a09ca6ebd15aa41c4c1ab4150ff8c54e6582b24` (@master) | MIT |
| vscode-ocp-cad-viewer | bernhard-42/vscode-ocp-cad-viewer | `fc19fe576c68bc6f8413cd1dcb557c1d66df0fc5` (@main) | Apache-2.0 |
| build123d-portable | build123d/build123d-portable | `c355a91fcec44a49ff38e1c0688937af8f99f7b4` (@main) | Apache-2.0 |
| partcad | partcad/partcad | `2218badb9ecc2c3ba8ecfed5a4e327aab87bf95e` (@devel) | Apache-2.0 |

## Dependency sources and transitive-license concerns

- The generation engine installs build123d-mcp from a pinned revision of the
  audited clone into an isolated uv-managed environment. PyPI installs are
  acceptable only with a recorded version plus hash verification once the
  first release pin exists.
- Known transitive stack: `mcp`, `build123d` (0.10–0.11), `cadquery-ocp` /
  `cadquery-ocp-novtk` (OCCT underneath; LGPL-2.1-with-exception — binary
  linkage through wheels does not impose reciprocal obligations on CADForge
  source), `vtk>=9.3` (rendering path; VTK ships its own permissive BSD-style
  license; verify at G-04 if render output is redistributed), `resvg-py`
  (pre-built Rust wheels), `scipy`, `defusedxml`.
- Sidecar upstream constrains `cadquery-ocp-novtk != 7.9.3.1.1` (broken macOS
  wheel). Keep that constraint when reproducing the environment.
- Before any release: run `uv pip-audit` against the generation engine
  environment and record results alongside CADForge's own audit.

## Execution boundary

- Generated or user-influenced Python executes ONLY inside the build123d-mcp
  sidecar process with its sandbox layers enabled: AST check, restricted
  builtins (`open`/`eval`/`exec`/`compile`/dunder access blocked), import
  allowlist (os/pathlib/shutil/socket/urllib/subprocess blocked by default).
  Never inside OpenCADBridge, never in the MCP server process itself.
- Transport is local stdio only. The sidecar's HTTP mode has no built-in
  authentication and is PROHIBITED for any CADForge launch mode; the
  orchestrator launcher must reject any configuration requesting it, and a
  negative integration test must pin that rejection.
- First-alpha constraint discovered in the integration spike: on Windows, the
  default worker-subprocess mode hangs on the first sandboxed import
  (`from build123d import *` exceeds 900 s while direct import costs ~4 s);
  `--in-process` completes in ~4 s and passed all 15 spike checks. Until
  upstream fixes worker spawn plumbing, CADForge launches the sidecar with
  `--in-process` and compensates at the orchestrator level. The in-process
  degradation is broader than crash containment alone and is accepted only
  for the local single-user alpha with these compensations:
  - No worker crash containment: sidecar crashes are session-fatal; designs
    rebuild deterministically from DesignSpec plus parameters.
  - No operation timeouts inside the sidecar (native OCC calls are
    uninterruptible in-process): every orchestrator-side call carries a hard
    deadline; on breach the ENTIRE sidecar process tree is killed
    (`taskkill /T` or an equivalent Windows Job Object), never just the
    direct child.
  - `--memory-limit-mb` / `--cpu-limit-s` are ignored by upstream in this
    mode: RAM exhaustion is mitigated only by recipe complexity budgets and
    the process-tree kill above; document per-family expected memory in the
    recipe metadata.
  - The validity gate may silently skip mesh-level checks for large/complex
    parts in-process: CADForge verification reports MUST record the observed
    gate depth and any skipped check classes so a shallow validation can
    never masquerade as a full one.
  - Relative artifact filenames resolve against the sidecar's working
    directory: the orchestrator MUST pin the sidecar CWD to the workspace
    root AND pass explicit absolute artifact paths under that root; a
    confinement regression test must prove both.
  - The mode choice is re-evaluated per platform at G-09 packaging rather
    than being hardcoded; if upstream repairs worker-spawn plumbing on
    Windows, subprocess mode (with its containment) becomes preferred again.
- All generated artifacts must be written to explicit absolute paths under
  the approved workspace root; the spike observed both default temp escapes
  (render without `save_to`) and CWD-relative resolution, so the orchestrator
  enforces path confinement centrally.
- The generation environment runs `pip-audit` when it first materializes at
  G-02 and again before any release, recording results alongside CADForge's
  own audit.
- No bridge tokens, FreeCAD credentials, or host paths are passed to the
  sidecar environment.

## Update policy

- Upgrades are deliberate: bump the recorded pin, re-run license scan,
  re-run the sidecar integration suite (startup, execute, measure, validate,
  export STEP/STL, sandbox refusals, cleanup), then update this file.
- Security-relevant upstream releases (sandbox, export, transport) trigger an
  off-cycle review.
- Floating branches (`main`/`devel`/`dev`) are re-audited before every
  adoption decision; production environments always install exact pins.

## SBOM and provenance expectations

- Every generated-model manifest records: DesignSpec version, recipe family,
  generator backend name/version, sidecar pin, build123d version, OCCT
  version, parameter set, units, artifact hashes, and timestamps.
- Reused recipe entries carry upstream slug, commit, license, and local
  modification notes (Cadless/MIT entries included).
- Release engineering produces a component inventory (names + versions) for
  the generation engine alongside the existing CADForge package manifests;
  a full CycloneDX SBOM becomes required at G-09 packaging.
