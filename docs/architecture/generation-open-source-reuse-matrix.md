# Generation Track Open-Source Reuse Matrix

Retrieved and pinned on 2026-08-24. Exact revisions were cloned outside this
repository under `F:\Skill_WORK\CODE\external\cad-generation` and audited from
their LICENSE files at the recorded pins. Nothing is vendored into CADForge by
this document; every dependency or sidecar decision remains gated by the
generation-track ExecPlan.

Reuse modes: `dependency`, `external sidecar`, `adapted source`,
`recipe/data reuse`, `architecture reference`, `rejected`.

| Upstream | Pin (2026-08-24) | License | Capability | Reuse Mode | CADForge Layer | Decision | Reason |
| --- | --- | --- | --- | --- | --- | --- | --- |
| gumyr/build123d | `2851b01` @dev | Apache-2.0 | Parametric B-Rep modeling kernel over OCCT | dependency (`build123d>=0.10,<0.12` range as pinned by sidecar) | G-02 generation kernel | ADOPT AS DEPENDENCY | Mature parameter-first modeling; do not rebuild box/extrude/boolean kernels. Controlling dimensions stay named parameters in recipe source. |
| CadQuery/OCP (cadquery-ocp / cadquery-ocp-novtk) | transitive via build123d; sidecar constrains `!=7.9.3.1.1` | Apache-2.0 (OCP bindings); OCCT LGPL-2.1-with-exception underneath | Low-level OCCT bindings | transitive dependency only | G-02/G-03 | NO DIRECT COUPLING | Direct OCP code only if a validation/measurement need cannot be expressed through build123d; avoids kernel lock-in. |
| gumyr/bd_warehouse | `9d0dc94` @main | Apache-2.0 | Standard mechanical components (fasteners, threads, bearings) | optional dependency, evaluated per family | G-05 recipes | DEFER TO RECIPE NEEDS | Adopt when a recipe family needs standardized hardware; never hand-recreate audited standard parts. |
| pzfreo/build123d-mcp | `af2abe9` @main (0.3.83.dev) | Apache-2.0 | MCP execution sidecar: sandboxed execute, measure, validate, export STEP/STL/SVG/DXF/3MF, render, repair advice, snapshots | external sidecar (local stdio), with one documented adaptation | G-02/G-03/G-04 execution+measurement | ADOPT AS SIDECAR (in-process mode on Windows initially) | Integration spike 2026-08-24: 15/15 checks PASS with `--in-process`; default worker-subprocess mode hangs on first sandboxed import on Windows (>=900 s vs 3.9 s direct). CADForge owns bounded timeouts at orchestrator level to compensate for in-process mode's reduced crash containment. HTTP mode is prohibited (unauthenticated). Revisit worker mode when upstream fixes spawn plumbing; prefer contributing the fix upstream. |
| earthtojake/text-to-cad (CAD Skills) | `0b40b5e` @main | MIT | CAD brief workflow, measurement discipline, snapshot review, repair loop, viewer skill | architecture reference + adapted MIT workflow guidance with attribution | G-04 repair loop; agent workflow docs | ADAPT WORKFLOW, NOT CODE DROP | Its generate→inspect→measure→snapshot→repair discipline becomes CADForge verifier-loop requirements. No wholesale copy into OpenCADBridge; generated Python never executes inside the trusted bridge. |
| cadlesslab/Cadless | `5f1b775` @main | MIT (InnoLingua Inc.) | AST validation, process isolation, repair loop, catalog of parametric examples, manifest/provenance | architecture reference + recipe/data reuse with provenance records | G-01/G-04/G-05 | SELECTIVE RECIPE REUSE | Catalog entries (furniture, enclosures, phone-case foundations) may seed the recipe library; each entry keeps upstream commit, license, and modification record. Isolation patterns inform the orchestrator. |
| jdilla1277/agentcad | `7e3a41d` @main (clone dir `agentcad-jdilla`) | Apache-2.0 | Versioned STEP generation, structured stdout JSON, geometric metrics/diff, exports | architecture reference | G-03 metrics/diff | REFERENCE ONLY | Compare against build123d-mcp capabilities; avoid running two overlapping generation engines. Borrow metric/diff output shapes where they fit CADForge verification reports. |
| n3r/AgentCAD | `865b7ca` @main (clone dir `agentcad-n3r`) | Apache-2.0 (license audit passed 2026-08-24) | PARAMS+build(p) part contract, parameter metadata, safe_fillet/shell/bool helpers, assembly/connectors, kernel-as-referee | architecture reference (+ selective helper adaptation later) | G-01 contract shape; G-05 robustness; future assemblies | PATTERN ADOPTION | License permits reuse; adopt contract patterns (bounds/unit metadata, safe-helper classify→bounded-fallback→structured-error) after build123d-mcp integration proves which helpers are needed. |
| bernhard-42/three-cad-viewer | `7a09ca6` @master | MIT | Hierarchical Three.js CAD viewing with measurement affordances | candidate viewer dependency (G-04 preview) | preview | EVALUATE AT G-04 | Choose between this and the CAD Skills viewer during G-04; localhost-only requirement applies either way. |
| bernhard-42/vscode-ocp-cad-viewer | `fc19fe5` @main | Apache-2.0 | OCP/build123d viewer incl. standalone localhost operation | evaluation reference for viewer path | preview | EVALUATE AT G-04 | Study standalone operation pattern; primary viewer decision deferred to G-04 with one chosen path. |
| build123d/build123d-portable | `c355a91` @main | Apache-2.0 | Portable build123d environments; Windows long-path/self-extract lessons | packaging study | G-09 | STUDY ONLY | Extract Windows packaging lessons for `cadforge-engine-build123d`; do not ship its VS Code environment. |
| partcad/partcad | `2218bad` @devel | Apache-2.0 | Multi-platform CAD project/package organization, caching, BOM concepts | study/reference | G-09+ | STUDY LATER | Audit deeper before any reuse; relevant to package organization after first alpha. |

## Decisions summary

- Core generator: build123d as a normal dependency, consumed through the
  build123d-mcp sidecar boundary.
- Generation/validation sidecar: build123d-mcp via local stdio,
  `--in-process` on Windows until upstream worker-spawn is fixed; CADForge
  orchestrator enforces bounded time and artifact paths.
- Workflow discipline: adapted CAD Skills patterns with attribution.
- Recipe acceleration: Cadless catalog entries reused with provenance.
- Viewer: single-path decision deferred to G-04 between three-cad-viewer and
  the CAD Skills viewer stack; no custom renderer.
- Prohibited regardless of decision: network-exposed sidecar HTTP mode,
  executing generated Python inside OpenCADBridge, floating-main integrations.

## Spike evidence summary (2026-08-24)

Client: MCP stdio client against pinned `af2abe9` installed into a dedicated
uv venv from the audited clone. Result: 15/15 checks passed using
`--in-process --exec-timeout 300` plus an explicit warm-up import (~4 s).
The fifteen checks are exactly those enumerated in
`tests/evidence/generation-sidecar/spike-2026-08-24.json`: tool discovery;
warm-up import; parametric Box(120,70,30) build with exact volume
2.52e5 mm^3; exact measure of 120/70/30; B-Rep validity gate PASS; STEP export
(ISO-10303-21 header); STL export; SVG render; typed SecurityError refusals for
open/subprocess/socket/eval; typed SyntaxError refusal; session survival across
refusals; no filesystem leak artifacts. Server process termination after client
close was additionally observed in earlier spike runs but is not one of the
fifteen recorded checks. Default worker-subprocess mode failed the same suite
due to the hang described above; that failure mode and the in-process
constraint are recorded in `docs/security/generation-supply-chain.md`.
