<div align="center">

<img src="docs/assets/banner.svg" alt="CADForge: verified, unit-explicit CAD for AI agents" width="100%"/>

<br/>

[![CI](https://github.com/shadmanrahman1/CAD_MCP/actions/workflows/ci.yml/badge.svg)](https://github.com/shadmanrahman1/CAD_MCP/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-22d3ee.svg)](LICENSE)
[![Python 3.11](https://img.shields.io/badge/python-3.11-6366f1.svg)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/MCP-native-22d3ee.svg)](https://modelcontextprotocol.io)
[![FreeCAD 1.1](https://img.shields.io/badge/FreeCAD-1.1-6366f1.svg)](https://www.freecad.org/)
[![Status: alpha](https://img.shields.io/badge/status-alpha-f59e0b.svg)](#status--honest-limits)

**Give any MCP-capable AI agent a real CAD workshop: generate parametric parts, verify the geometry numerically, check 3D-printability, and open the result in FreeCAD.**

[Quickstart](#-quickstart-3-steps) · [Gallery](#-gallery) · [Tools](#-the-9-mcp-tools) · [Agent guide](docs/agent-guide.md) · [Troubleshooting](docs/troubleshooting.md) · [Contributing](CONTRIBUTING.md)

</div>

---

## Why CADForge?

Most "text-to-CAD" tools let an LLM run arbitrary scripts and hope the screenshot looks right. CADForge takes the opposite approach: **the agent describes what it wants in a strict, unit-explicit schema, and the server proves what it got.**

| | Typical script wrapper | **CADForge** |
| :--- | :--- | :--- |
| Input | Arbitrary Python | Strict schemas, unknown fields rejected, every dimension in `mm`/`deg` |
| Success signal | "It ran" / a screenshot | Kernel B-Rep assertions (bounding box, holes, wall thickness, volume) |
| Printing | Not considered | Watertight/manifold check, overhang ratio, support need, filament mass |
| FreeCAD | Fire-and-forget | Read-only inspection with state fingerprints, plus an open-in-GUI launcher |
| Safety | Code execution | No arbitrary Python exposed; geometry built in an isolated sidecar |

## 🚀 Quickstart (3 steps)

**Requirements:** [`uv`](https://docs.astral.sh/uv/getting-started/installation/) and Git. [FreeCAD 1.1](https://www.freecad.org/downloads.php) is optional (only for live inspection and the GUI launcher).

**1. Clone and install** (includes the CAD generation engine):

```bash
git clone https://github.com/shadmanrahman1/CAD_MCP.git
cd CAD_MCP
uv sync --extra generation
```

**2. Check it works:**

```bash
uv run cadforge doctor
```

**3. Plug it into your agent**: add this to your client's MCP config (use the absolute path to the clone):

```json
{
  "mcpServers": {
    "cadforge": {
      "command": "uv",
      "args": ["run", "--directory", "/absolute/path/to/CAD_MCP", "opencad-mcp"],
      "env": { "CADFORGE_WORKSPACE_ROOT": "/absolute/path/to/CAD_MCP/.cadforge-workspace" }
    }
  }
}
```

That's it. Ask your agent: *"Use cadforge to design a 60 mm flange with a 20 mm bore and six M5 holes, then check if it's printable."*

<details>
<summary><b>Config for specific clients</b> (Claude Desktop, Claude Code, Cursor, Codex, Antigravity)</summary>

| Client | Where | Notes |
| :--- | :--- | :--- |
| **Claude Desktop** | `claude_desktop_config.json` | Paste the JSON above |
| **Claude Code** | CLI | `claude mcp add cadforge -- uv run --directory /abs/path/CAD_MCP opencad-mcp` |
| **Cursor** | `.cursor/mcp.json` | Paste the JSON above |
| **Codex / Antigravity / others** | their MCP settings | Any client that speaks MCP over **stdio** works |

More examples and Windows paths: [docs/setup/006f-mcp-clients.md](docs/setup/006f-mcp-clients.md).

</details>

> **Tip, no clone:** `uvx --from "git+https://github.com/shadmanrahman1/CAD_MCP" opencad-mcp` runs the server directly from GitHub (read-only tools; add `--with build123d-mcp` for generation).

## 🎨 Gallery

Everything below was produced by CADForge through its own MCP tools and then opened in FreeCAD.

<table>
<tr>
<td width="50%" align="center"><img src="docs/assets/showcase-cyberdeck.png" alt="Parametric cyberdeck enclosure"/><br/><b>J-7 Cyberdeck Enclosure — Isometric</b><br/><sub>Angled phone cradle, vented lid, fan guard, heatsink &amp; brass standoffs (<code>cyberdeck-enclosure/0.1</code>)</sub></td>
<td width="50%" align="center"><img src="docs/assets/showcase-cyberdeck-exploded.png" alt="Exploded cyberdeck assembly"/><br/><b>J-7 Cyberdeck Enclosure — Exploded View</b><br/><sub>Multi-body B-Rep assembly with per-component RGB materials and interference verification</sub></td>
</tr>
<tr>
<td width="50%" align="center"><img src="docs/assets/showcase-exoskeleton.png" alt="Six-bar hand exoskeleton isometric"/><br/><b>Six-Bar Hand Exoskeleton — Isometric</b><br/><sub>14-part Watt-I planar rehabilitation mechanism synthesized via declarative CSG (<code>csg_parts</code>)</sub></td>
<td width="50%" align="center"><img src="docs/assets/showcase-exoskeleton-lateral.png" alt="Six-bar hand exoskeleton lateral view"/><br/><b>Six-Bar Hand Exoskeleton — Lateral Linkage</b><br/><sub>Exact link-length synthesis (<i>L</i><sub>1</sub>–<i>L</i><sub>9</sub>) from MDPI <i>Biomimetics</i> 2024, 9(10), 616</sub></td>
</tr>
</table>

## 🧰 The 9 MCP tools

| Tool | Mode | What it does |
| :--- | :---: | :--- |
| `cadforge_generate` | ✏️ sandboxed write | Build B-Rep from a recipe **or** declarative CSG parts → STEP + STL, run assertions, render previews, analyse printability, optionally export `.FCStd` / open FreeCAD |
| `cadforge_generation_capabilities` | 🔍 read | List the 14 recipes with defaults and ready-to-run examples, or **reverse-engineer** a STEP/STL (`inspect_step_path`) into a starter spec |
| `cadforge_health` | 🔍 read | Layered health check: server, bridge, protocol, FreeCAD runtime |
| `cadforge_capabilities` | 🔍 read | Active tool surface, limits and safety boundaries |
| `cadforge_active_document` | 🔍 read | Snapshot of the active FreeCAD document |
| `cadforge_list_objects` | 🔍 read | Paginated object listing with opaque, stable references |
| `cadforge_inspect_object` | 🔍 read | Allow-listed, unit-explicit properties of one object |
| `cadforge_dependencies` | 🔍 read | Bounded direct dependency graph |
| `cadforge_hierarchy` | 🔍 read | Bounded containment tree (`Part`, `Body`, sketches, features) |

The four FreeCAD tools need FreeCAD running with the bundled **OpenCADBridge** add-on; the two generation tools do **not** need FreeCAD.

## 🔁 How it works

```mermaid
flowchart LR
    A["🤖 Agent<br/>(Claude, Cursor, Codex…)"] -- "MCP / stdio" --> B["CADForge server<br/><code>opencad-mcp</code>"]
    B --> C["Strict schemas<br/>(mm / deg, extra=forbid)"]
    C --> D["Generation sidecar<br/><code>build123d-mcp</code><br/>recipes + declarative CSG"]
    D --> E["Verify<br/>assertions · printability · previews"]
    E --> F[("STEP · STL · FCStd")]
    B -. "loopback + token" .-> G["FreeCAD 1.1<br/>OpenCADBridge (read-only)"]
    F --> G
```

1. **Discover**: `cadforge_generation_capabilities` returns recipes, defaults and examples.
2. **Generate**: `cadforge_generate` with a `design_spec` (recipe) or `csg_parts` (free-form).
3. **Verify**: the response includes assertion results, a `printability` report and optional inline PNG previews. *Never trust "it ran"; read `status` and `verification_summary`.*

### Free-form design with declarative CSG

No recipe fits? Compose parts from primitives. Still no arbitrary code:

```json
{
  "csg_parts": [{
    "part_id": "base_plate",
    "color_rgb": [0.2, 0.5, 0.9],
    "operations": [
      { "kind": "box", "length_mm": 80, "width_mm": 50, "height_mm": 6 },
      { "kind": "cylinder", "mode": "subtract", "diameter_mm": 5, "height_mm": 8,
        "center_mm": [30, 18, 0] }
    ]
  }],
  "analyze_printability": true,
  "export_fcstd": true
}
```

Supported kinds: `box`, `cylinder` (round or `sides: 6` prisms), `sphere`, `cone`, `hull_wedge`, `linear_pattern`, `polar_pattern`; modes `add` / `subtract` / `intersect`.

## 📦 Recipe catalog (14)

<details>
<summary><b>Single parts (9)</b></summary>

`table` · `bracket` · `spacer-adapter` · `mounting-plate` · `flange` · `pulley` · `device-stand` · `electronics-enclosure` · `phone-case`

</details>

<details>
<summary><b>Multi-component assemblies (5)</b></summary>

`table-assembly` · `enclosure-lid` · `shaft-pulley` · `fan-assembly` · **`cyberdeck-enclosure`**

</details>

Each recipe has feasibility pre-checks, explicit-`mm` parameters and an analytic volume benchmark. Call `cadforge_generation_capabilities` for the exact `default_parameters` and `example_design_spec` of each.

## 🖥️ Opening results in FreeCAD

`cadforge_generate` with `"open_in_freecad_gui": true` exports a colour-coded `.FCStd` and launches FreeCAD on your desktop with **left-drag = rotate**, right-drag = pan, scroll = zoom. Install the live-inspection add-on with `./scripts/build-freecad-addon.ps1` (see [docs/setup](docs/setup/)).

## Status & honest limits

CADForge is **alpha**. Please read before relying on it:

- **Platform:** developed and CI-tested on **Windows 10/11**. The generation engine is plain Python and should work on Linux/macOS (`scripts/bootstrap.sh` is provided) but is **not yet verified there**. Reports welcome.
- **Python:** 3.11 only (`>=3.11,<3.12`).
- **FreeCAD:** validated against 1.1.x; the bridge is **read-only** today (mutation tools are specified but not public).
- **Not for production decisions:** printability numbers are geometric heuristics, not FEA or a slicer. Do not use for safety-critical parts.
- **Not on PyPI yet:** install from Git as shown above.

## 🛡️ Security model

- **No arbitrary Python** is exposed to callers; geometry comes from validated specs and runs in an isolated sidecar process.
- **Strict schemas**: unknown fields are rejected before reaching any backend.
- **Loopback-only** FreeCAD bridge with a per-session token (`OPENCAD_BRIDGE_TOKEN`).
- Stable identities: raw `FaceN`/`EdgeN` labels are never exposed.
- Vulnerability reports: see [SECURITY.md](SECURITY.md).

## 🧪 Development

```bash
uv sync --all-groups --extra generation
uv run ruff check . && uv run ruff format --check .
uv run pyright
uv run pytest
```

Windows users can run `.\scripts\bootstrap.ps1`; Linux/macOS: `./scripts/bootstrap.sh`. See [CONTRIBUTING.md](CONTRIBUTING.md), [CHANGELOG.md](CHANGELOG.md) and the [architecture decision records](docs/adr/).

Environment variables are listed in [`.env.example`](.env.example).

## Acknowledgements

Built on [build123d](https://github.com/gumyr/build123d), the [Model Context Protocol](https://modelcontextprotocol.io) Python SDK and [FreeCAD](https://www.freecad.org/). Third-party notices: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## License

[MIT](LICENSE) © OpenCAD Forge contributors
