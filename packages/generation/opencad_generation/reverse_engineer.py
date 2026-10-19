"""Analytical CAD reverse-engineering, STEP/STL inspection, and starter DesignSpec synthesis.

This module inspects existing CAD artifacts (`.step`, `.stp`, `.stl`, `.3mf`)
using the sandboxed geometry sidecar, extracts explicit millimetre bounding
boxes, volumes, holes, hole patterns, and cylindrical bosses without exposing
unstable topology names (`FaceN`/`EdgeN`), and synthesizes a schema-validated
`DesignSpec` v0.1 ready for `cadforge_generate`.
"""

from __future__ import annotations

import math
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from opencad_designspec.spec import DesignSpec

from opencad_generation.errors import GenerationError, GenerationErrorCode
from opencad_generation.paths import prepare_workspace, resolve_artifact_path

_ALLOWED_CAD_EXTENSIONS = frozenset({".step", ".stp", ".stl", ".3mf"})
_SAFE_STEM = re.compile(r"[^a-zA-Z0-9_-]+")


@dataclass(frozen=True)
class CadInspectionReport:
    """Bounded, unit-explicit reverse-engineering report for an imported CAD file."""

    source_file: str
    format: str
    object_name: str
    valid: bool
    validation_summary: str
    volume_mm3: float
    bounding_box_mm: dict[str, float]
    topology: dict[str, int]
    holes: tuple[dict[str, Any], ...]
    hole_patterns: tuple[dict[str, Any], ...]
    bosses: tuple[dict[str, Any], ...]
    suggested_family: str
    suggested_design_spec: dict[str, Any]
    printability: dict[str, Any] | None = None

    def model_dump(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "source_file": self.source_file,
            "format": self.format,
            "object_name": self.object_name,
            "units": "mm",
            "valid": self.valid,
            "validation_summary": self.validation_summary,
            "volume_mm3": self.volume_mm3,
            "bounding_box_mm": dict(self.bounding_box_mm),
            "topology": dict(self.topology),
            "holes": [dict(h) for h in self.holes],
            "hole_patterns": [dict(p) for p in self.hole_patterns],
            "bosses": [dict(b) for b in self.bosses],
            "suggested_family": self.suggested_family,
            "suggested_design_spec": dict(self.suggested_design_spec),
        }
        if self.printability is not None:
            payload["printability"] = dict(self.printability)
        return payload


def _sanitize_design_id(raw: str) -> str:
    cleaned = _SAFE_STEM.sub("-", raw.strip().lower()).strip("-_")
    if not cleaned or not cleaned[0].isalpha():
        cleaned = f"rev-{cleaned}" if cleaned else "reverse-engineered-part"
    if len(cleaned) < 3:
        cleaned = f"{cleaned}-part"
    return cleaned[:64]


def _param_def(
    name: str,
    description: str,
    default: float,
    *,
    min_scale: float = 0.25,
    max_scale: float = 4.0,
    hard_min: float = 0.5,
    hard_max: float = 5000.0,
) -> dict[str, Any]:
    val = round(max(hard_min, float(default)), 4)
    lo = round(max(hard_min, min(val * min_scale, val - 1.0 if val > 1.5 else hard_min)), 4)
    hi = round(min(hard_max, max(val * max_scale, val + 10.0)), 4)
    if lo > val:
        lo = val
    if hi < val:
        hi = val
    return {
        "name": name,
        "description": f"{description} (mm)",
        "minimum": float(lo),
        "maximum": float(hi),
        "default": float(val),
    }


def draft_design_spec_from_observation(
    *,
    design_id: str,
    length_mm: float,
    width_mm: float,
    height_mm: float,
    volume_mm3: float,
    holes: list[dict[str, Any]] | tuple[dict[str, Any], ...] = (),
    hole_patterns: list[dict[str, Any]] | tuple[dict[str, Any], ...] = (),
) -> tuple[str, dict[str, Any]]:
    """Synthesize a valid DesignSpec v0.1 from observed CAD measurements and features."""
    safe_id = _sanitize_design_id(design_id)
    l_mm = round(max(1.0, float(length_mm)), 4)
    w_mm = round(max(1.0, float(width_mm)), 4)
    h_mm = round(max(1.0, float(height_mm)), 4)
    hole_list = list(holes)
    pattern_list = list(hole_patterns)

    is_circular_xy = abs(l_mm - w_mm) <= max(0.5, 0.02 * max(l_mm, w_mm))
    outer_dia = round((l_mm + w_mm) / 2.0, 4)

    # 1. Circular Flange: circular footprint + >=3 holes (bore + bolt circle or bolt holes)
    if is_circular_xy and len(hole_list) >= 3:
        diameters = sorted(float(h.get("diameter_mm", 5.0)) for h in hole_list)
        bore_dia = round(diameters[-1], 4)
        bolt_dia = round(diameters[0], 4)
        bolt_holes = [
            h for h in hole_list if abs(float(h.get("diameter_mm", 0.0)) - bolt_dia) <= 0.5
        ]
        raw_count = len(bolt_holes) if len(bolt_holes) >= 2 else len(hole_list) - 1
        bolt_count = float(max(2, min(24, raw_count)))
        # Estimate bolt circle diameter from radial distance of bolt holes or pattern
        bcd = round((outer_dia + bore_dia) / 2.0, 4)
        for pat in pattern_list:
            if pat.get("type") == "bolt_circle" and float(pat.get("diameter_mm", 0.0)) > 0:
                bcd = round(float(pat["diameter_mm"]), 4)
                break
        else:
            radii = []
            for h in bolt_holes:
                loc = h.get("location_mm", [0.0, 0.0, 0.0])
                if isinstance(loc, list | tuple) and len(loc) >= 2:
                    r = math.hypot(float(loc[0]), float(loc[1]))
                    if r > 0.5:
                        radii.append(r)
            if radii:
                bcd = round(2.0 * (sum(radii) / len(radii)), 4)

        if bore_dia >= outer_dia:
            bore_dia = round(outer_dia * 0.4, 4)
        if bcd - bolt_dia <= bore_dia or bcd + bolt_dia >= outer_dia:
            bcd = round((outer_dia + bore_dia) / 2.0, 4)

        spec_dict = {
            "schema_version": "cadforge.design-spec/0.1",
            "design_id": safe_id,
            "units": "mm",
            "family": "flange",
            "description": f"Reverse-engineered circular flange ({outer_dia}x{h_mm} mm)",
            "parameters": [
                _param_def("outer_diameter", "Flange outer diameter", outer_dia),
                _param_def("bore_diameter", "Center bore diameter", bore_dia),
                _param_def("thickness", "Flange thickness", h_mm),
                _param_def("bolt_hole_diameter", "Bolt hole diameter", bolt_dia),
                _param_def("bolt_circle_diameter", "Bolt circle diameter", bcd),
                {
                    "name": "bolt_hole_count",
                    "description": "Number of bolt holes",
                    "minimum": 2.0,
                    "maximum": 24.0,
                    "default": bolt_count,
                },
            ],
            "components": [
                {
                    "component_id": "flange",
                    "kind": "ring_flange",
                    "quantity": 1,
                    "parameter_refs": ["outer_diameter", "bore_diameter", "thickness"],
                }
            ],
            "assertions": [
                {
                    "assertion": "bounding_box",
                    "length_mm": outer_dia,
                    "width_mm": outer_dia,
                    "height_mm": h_mm,
                },
                {"assertion": "hole_count", "count": int(bolt_count) + 1},
            ],
            "outputs": {"step": True, "stl": True, "preview_svg": True},
        }
        DesignSpec.model_validate(spec_dict)
        return "flange", spec_dict

    # 2. Cylindrical Spacer / Tube: circular footprint + 1 coaxial hole
    if is_circular_xy and len(hole_list) == 1:
        inner_dia = round(float(hole_list[0].get("diameter_mm", outer_dia * 0.5)), 4)
        if not 0.0 < inner_dia < outer_dia:
            inner_dia = round(outer_dia * 0.5, 4)
        spec_dict = {
            "schema_version": "cadforge.design-spec/0.1",
            "design_id": safe_id,
            "units": "mm",
            "family": "spacer_adapter",
            "description": (
                f"Reverse-engineered spacer (OD {outer_dia} mm, ID {inner_dia} mm, L {h_mm} mm)"
            ),
            "parameters": [
                _param_def("outer_diameter", "Outer diameter", outer_dia),
                _param_def("inner_diameter", "Inner bore diameter", inner_dia),
                _param_def("length", "Spacer length", h_mm),
            ],
            "components": [
                {
                    "component_id": "spacer",
                    "kind": "adapter",
                    "quantity": 1,
                    "parameter_refs": ["outer_diameter", "inner_diameter", "length"],
                }
            ],
            "assertions": [
                {
                    "assertion": "bounding_box",
                    "length_mm": outer_dia,
                    "width_mm": outer_dia,
                    "height_mm": h_mm,
                },
                {"assertion": "hole_count", "count": 1},
                {"assertion": "hole_diameter", "diameter_mm": inner_dia},
            ],
            "outputs": {"step": True, "stl": True, "preview_svg": True},
        }
        DesignSpec.model_validate(spec_dict)
        return "spacer_adapter", spec_dict

    # 3. Four-hole Mounting Plate: rectangular plate with 4 corner holes
    if len(hole_list) == 4 and h_mm < min(l_mm, w_mm):
        hole_dia = round(float(hole_list[0].get("diameter_mm", 6.0)), 4)
        abs_x = [
            abs(float(h["location_mm"][0]))
            for h in hole_list
            if isinstance(h.get("location_mm"), list | tuple) and len(h["location_mm"]) >= 2
        ]
        abs_y = [
            abs(float(h["location_mm"][1]))
            for h in hole_list
            if isinstance(h.get("location_mm"), list | tuple) and len(h["location_mm"]) >= 2
        ]
        inset_x = (
            round(max(hole_dia, l_mm / 2.0 - (sum(abs_x) / len(abs_x))), 4)
            if abs_x
            else round(max(hole_dia, l_mm * 0.1), 4)
        )
        inset_y = (
            round(max(hole_dia, w_mm / 2.0 - (sum(abs_y) / len(abs_y))), 4)
            if abs_y
            else round(max(hole_dia, w_mm * 0.125), 4)
        )
        if 2.0 * inset_x >= l_mm:
            inset_x = round(l_mm * 0.15, 4)
        if 2.0 * inset_y >= w_mm:
            inset_y = round(w_mm * 0.15, 4)
        spec_dict = {
            "schema_version": "cadforge.design-spec/0.1",
            "design_id": safe_id,
            "units": "mm",
            "family": "mounting_plate",
            "description": f"Reverse-engineered 4-hole mounting plate ({l_mm}x{w_mm}x{h_mm} mm)",
            "parameters": [
                _param_def("length", "Plate length", l_mm),
                _param_def("width", "Plate width", w_mm),
                _param_def("thickness", "Plate thickness", h_mm),
                _param_def("hole_diameter", "Corner hole diameter", hole_dia),
                _param_def("hole_inset_x", "Hole inset along X", inset_x),
                _param_def("hole_inset_y", "Hole inset along Y", inset_y),
            ],
            "components": [
                {
                    "component_id": "plate",
                    "kind": "panel",
                    "quantity": 1,
                    "parameter_refs": ["length", "width", "thickness"],
                }
            ],
            "assertions": [
                {
                    "assertion": "bounding_box",
                    "length_mm": l_mm,
                    "width_mm": w_mm,
                    "height_mm": h_mm,
                },
                {"assertion": "hole_count", "count": 4},
                {"assertion": "hole_diameter", "diameter_mm": hole_dia},
            ],
            "outputs": {"step": True, "stl": True, "preview_svg": True},
        }
        DesignSpec.model_validate(spec_dict)
        return "mounting_plate", spec_dict

    # 4. Two-hole Bracket: rectangular plate with 2 holes (or general hole-bearing bracket)
    if len(hole_list) == 2 and h_mm <= min(l_mm, w_mm):
        hole_dia = round(float(hole_list[0].get("diameter_mm", 5.0)), 4)
        loc0 = hole_list[0].get("location_mm", [-l_mm * 0.3, 0.0, 0.0])
        loc1 = hole_list[1].get("location_mm", [l_mm * 0.3, 0.0, 0.0])
        spacing = round(
            math.hypot(float(loc1[0]) - float(loc0[0]), float(loc1[1]) - float(loc0[1])),
            4,
        )
        if spacing <= 0.0 or spacing + hole_dia >= l_mm:
            spacing = round(l_mm * 0.65, 4)
        spec_dict = {
            "schema_version": "cadforge.design-spec/0.1",
            "design_id": safe_id,
            "units": "mm",
            "family": "bracket",
            "description": f"Reverse-engineered 2-hole mounting bracket ({l_mm}x{w_mm}x{h_mm} mm)",
            "parameters": [
                _param_def("length", "Bracket length", l_mm),
                _param_def("width", "Bracket width", w_mm),
                _param_def("thickness", "Bracket thickness", h_mm),
                _param_def("hole_diameter", "Mounting hole diameter", hole_dia),
                _param_def("hole_center_spacing", "Center-to-center hole spacing", spacing),
            ],
            "components": [
                {
                    "component_id": "bracket",
                    "kind": "panel",
                    "quantity": 1,
                    "parameter_refs": ["length", "width", "thickness"],
                }
            ],
            "assertions": [
                {
                    "assertion": "bounding_box",
                    "length_mm": l_mm,
                    "width_mm": w_mm,
                    "height_mm": h_mm,
                },
                {"assertion": "wall_thickness", "thickness_mm": h_mm},
                {"assertion": "hole_count", "count": 2},
                {"assertion": "hole_diameter", "diameter_mm": hole_dia},
                {"assertion": "hole_spacing", "spacing_mm": spacing},
            ],
            "outputs": {"step": True, "stl": True, "preview_svg": True},
        }
        DesignSpec.model_validate(spec_dict)
        return "bracket", spec_dict

    # 5. Open-top Electronics Enclosure: hollow box
    bbox_vol = l_mm * w_mm * h_mm
    is_hollow_enclosure = (
        len(hole_list) == 0 and 0.0 < volume_mm3 < 0.85 * bbox_vol and h_mm >= 10.0
    ) or (0.0 < volume_mm3 < 0.65 * bbox_vol and h_mm >= 15.0 and min(l_mm, w_mm) >= 25.0)
    if is_hollow_enclosure:
        wall_t = round(max(1.5, min(l_mm, w_mm) * 0.03), 4)
        floor_t = round(max(1.5, h_mm * 0.06), 4)
        spec_dict = {
            "schema_version": "cadforge.design-spec/0.1",
            "design_id": safe_id,
            "units": "mm",
            "family": "electronics_enclosure",
            "description": f"Reverse-engineered hollow enclosure ({l_mm}x{w_mm}x{h_mm} mm)",
            "parameters": [
                _param_def("outer_length", "Outer enclosure length", l_mm),
                _param_def("outer_width", "Outer enclosure width", w_mm),
                _param_def("outer_height", "Outer enclosure height", h_mm),
                _param_def("wall_thickness", "Side wall thickness", wall_t),
                _param_def("floor_thickness", "Floor thickness", floor_t),
            ],
            "components": [
                {
                    "component_id": "enclosure_body",
                    "kind": "shell_wall",
                    "quantity": 1,
                    "parameter_refs": ["outer_length", "outer_width", "outer_height"],
                }
            ],
            "assertions": [
                {
                    "assertion": "bounding_box",
                    "length_mm": l_mm,
                    "width_mm": w_mm,
                    "height_mm": h_mm,
                }
            ],
            "outputs": {"step": True, "stl": True, "preview_svg": True},
        }
        DesignSpec.model_validate(spec_dict)
        return "electronics_enclosure", spec_dict

    # Default fallback: parametric bracket plate sized to observed bounding box
    hole_dia = round(min(5.0, min(l_mm, w_mm) * 0.15), 4)
    spacing = round(max(hole_dia + 2.0, l_mm * 0.65), 4)
    spec_dict = {
        "schema_version": "cadforge.design-spec/0.1",
        "design_id": safe_id,
        "units": "mm",
        "family": "bracket",
        "description": f"Reverse-engineered bracket from {l_mm}x{w_mm}x{h_mm} mm envelope",
        "parameters": [
            _param_def("length", "Bracket length", l_mm),
            _param_def("width", "Bracket width", w_mm),
            _param_def("thickness", "Bracket thickness", h_mm),
            _param_def("hole_diameter", "Mounting hole diameter", hole_dia),
            _param_def("hole_center_spacing", "Center-to-center hole spacing", spacing),
        ],
        "components": [
            {
                "component_id": "bracket",
                "kind": "panel",
                "quantity": 1,
                "parameter_refs": ["length", "width", "thickness"],
            }
        ],
        "assertions": [
            {
                "assertion": "bounding_box",
                "length_mm": l_mm,
                "width_mm": w_mm,
                "height_mm": h_mm,
            },
            {"assertion": "hole_count", "count": 2},
            {"assertion": "hole_diameter", "diameter_mm": hole_dia},
            {"assertion": "hole_spacing", "spacing_mm": spacing},
        ],
        "outputs": {"step": True, "stl": True, "preview_svg": True},
    }
    DesignSpec.model_validate(spec_dict)
    return "bracket", spec_dict


def _compute_stl_signed_volume(stl_path: Path) -> float:
    """Compute signed tetrahedral mesh volume (mm^3) for binary or ASCII STL files."""
    import struct

    try:
        data = stl_path.read_bytes()
        if len(data) >= 84:
            tri_count = struct.unpack("<I", data[80:84])[0]
            if 0 < tri_count <= 2_000_000 and len(data) == 84 + 50 * tri_count:
                total = 0.0
                offset = 84
                unpack_tri = struct.Struct("<12fH").unpack_from
                for _ in range(tri_count):
                    vals = unpack_tri(data, offset)
                    x1, y1, z1, x2, y2, z2, x3, y3, z3 = vals[3:12]
                    total += (
                        x1 * (y2 * z3 - z2 * y3)
                        - y1 * (x2 * z3 - z2 * x3)
                        + z1 * (x2 * y3 - y2 * x3)
                    )
                    offset += 50
                return abs(total) / 6.0
        text = data.decode("utf-8", errors="ignore")
        verts: list[tuple[float, float, float]] = []
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("vertex "):
                parts = stripped.split()
                if len(parts) >= 4:
                    verts.append((float(parts[1]), float(parts[2]), float(parts[3])))
        total = 0.0
        for idx in range(0, len(verts) - 2, 3):
            (x1, y1, z1), (x2, y2, z2), (x3, y3, z3) = verts[idx : idx + 3]
            total += x1 * (y2 * z3 - z2 * y3) - y1 * (x2 * z3 - z2 * x3) + z1 * (x2 * y3 - y2 * x3)
        return abs(total) / 6.0
    except Exception:  # noqa: BLE001
        return 0.0


def _stage_cad_file_in_workspace(cad_path: Path, workspace_root: Path) -> Path:
    source = Path(cad_path)
    if not source.exists() or not source.is_file() or source.is_symlink():
        raise GenerationError(
            GenerationErrorCode.ARTIFACT_MISSING,
            f"CAD file for inspection does not exist or is not a regular file: {source.name}",
        )
    ext = source.suffix.lower()
    if ext not in _ALLOWED_CAD_EXTENSIONS:
        raise GenerationError(
            GenerationErrorCode.WORKSPACE_ESCAPE,
            f"unsupported CAD file extension {ext!r}; expected .step, .stp, .stl, or .3mf",
        )
    root = prepare_workspace(workspace_root)
    safe_stem = _SAFE_STEM.sub("_", source.stem).strip("_") or "imported"
    staged = resolve_artifact_path(root, f"imports/{safe_stem}{ext}")
    staged.parent.mkdir(parents=True, exist_ok=True)
    if source.resolve() != staged.resolve():
        shutil.copy2(str(source), str(staged))
    return staged


def inspect_cad_file(
    cad_path: Path,
    *,
    backend: Any,
    workspace_root: Path,
    object_name: str = "imported_part",
) -> CadInspectionReport:
    """Import a STEP/STL/3MF file in the sidecar, extract features, and draft a DesignSpec."""
    staged = _stage_cad_file_in_workspace(cad_path, workspace_root)
    if not backend.health():
        backend.start()
        backend.warmup()

    summary = backend.import_cad_file(staged, name=object_name)
    bbox = summary.get("bbox", {}) if isinstance(summary.get("bbox"), dict) else {}
    l_mm = float(bbox.get("xsize", 0.0))
    w_mm = float(bbox.get("ysize", 0.0))
    h_mm = float(bbox.get("zsize", 0.0))
    vol_mm3 = float(summary.get("volume", 0.0))
    if vol_mm3 <= 0.0 and staged.suffix.lower() == ".stl":
        vol_mm3 = _compute_stl_signed_volume(staged)

    topology = {
        "solids": int(summary.get("solids", 0)),
        "faces": int(summary.get("faces", 0)),
        "edges": int(summary.get("edges", 0)),
        "vertices": int(summary.get("vertices", 0)),
    }

    holes_out: list[dict[str, Any]] = []
    patterns_out: list[dict[str, Any]] = []
    try:
        holes_payload = backend.find_holes_part(object_name)
        for item in holes_payload.get("holes", []):
            if not isinstance(item, dict):
                continue
            loc = item.get("location", [0.0, 0.0, 0.0])
            axis = item.get("axis", [0.0, 0.0, 1.0])
            holes_out.append(
                {
                    "diameter_mm": round(float(item.get("diameter", 0.0)), 4),
                    "depth_mm": round(float(item.get("depth", 0.0)), 4),
                    "through": bool(item.get("through", False)),
                    "location_mm": [round(float(c), 4) for c in loc[:3]]
                    if isinstance(loc, list | tuple)
                    else [0.0, 0.0, 0.0],
                    "axis": [round(float(c), 4) for c in axis[:3]]
                    if isinstance(axis, list | tuple)
                    else [0.0, 0.0, 1.0],
                }
            )
        for pat in holes_payload.get("patterns", []):
            if not isinstance(pat, dict):
                continue
            pat_entry: dict[str, Any] = {"type": str(pat.get("type", "unknown"))}
            if "diameter" in pat and isinstance(pat["diameter"], int | float):
                pat_entry["diameter_mm"] = round(float(pat["diameter"]), 4)
            if "pitch" in pat and isinstance(pat["pitch"], int | float):
                pat_entry["pitch_mm"] = round(float(pat["pitch"]), 4)
            if "holes" in pat and isinstance(pat["holes"], list):
                pat_entry["hole_count"] = len(pat["holes"])
            patterns_out.append(pat_entry)
    except Exception:  # noqa: BLE001
        pass

    bosses_out: list[dict[str, Any]] = []
    try:
        bosses_payload = backend.find_bosses_part(object_name)
        for item in bosses_payload.get("bosses", []):
            if not isinstance(item, dict):
                continue
            loc = item.get("location", [0.0, 0.0, 0.0])
            axis = item.get("axis", [0.0, 0.0, 1.0])
            bosses_out.append(
                {
                    "diameter_mm": round(float(item.get("diameter", 0.0)), 4),
                    "height_mm": round(float(item.get("height", 0.0)), 4),
                    "location_mm": [round(float(c), 4) for c in loc[:3]]
                    if isinstance(loc, list | tuple)
                    else [0.0, 0.0, 0.0],
                    "axis": [round(float(c), 4) for c in axis[:3]]
                    if isinstance(axis, list | tuple)
                    else [0.0, 0.0, 1.0],
                }
            )
    except Exception:  # noqa: BLE001
        pass

    valid = True
    validation_note = "imported_ok"
    try:
        valid, validation_note = backend.validate_part(object_name)
    except Exception:  # noqa: BLE001
        pass

    family, spec_dict = draft_design_spec_from_observation(
        design_id=Path(cad_path).stem,
        length_mm=l_mm,
        width_mm=w_mm,
        height_mm=h_mm,
        volume_mm3=vol_mm3,
        holes=holes_out,
        hole_patterns=patterns_out,
    )

    printability_dict: dict[str, Any] | None = None
    if staged.suffix.lower() == ".stl":
        try:
            from opencad_generation.printability import analyze_stl_printability

            printability_dict = analyze_stl_printability(staged).model_dump()
        except Exception:  # noqa: BLE001
            printability_dict = None

    return CadInspectionReport(
        source_file=Path(cad_path).name,
        format=str(summary.get("format", staged.suffix.lstrip(".").lower())),
        object_name=object_name,
        valid=valid,
        validation_summary=validation_note,
        volume_mm3=round(vol_mm3, 4),
        bounding_box_mm={
            "length_mm": round(l_mm, 4),
            "width_mm": round(w_mm, 4),
            "height_mm": round(h_mm, 4),
        },
        topology=topology,
        holes=tuple(holes_out),
        hole_patterns=tuple(patterns_out),
        bosses=tuple(bosses_out),
        suggested_family=family,
        suggested_design_spec=spec_dict,
        printability=printability_dict,
    )


def compare_with_reference_step(
    *,
    backend: Any,
    generated_name: str,
    reference_step_path: Path,
    workspace_root: Path,
) -> dict[str, Any]:
    """Compare a generated session shape against a reference STEP/STL file."""
    staged = _stage_cad_file_in_workspace(reference_step_path, workspace_root)
    ref_name = "cadforge_reference_target"
    ref_summary = backend.import_cad_file(staged, name=ref_name)
    gen_meas = backend.measure_part(generated_name)

    gen_vol = float(gen_meas.get("volume", 0.0))
    ref_vol = float(ref_summary.get("volume", 0.0))
    vol_delta = round(gen_vol - ref_vol, 4)
    vol_rel_error = round(abs(gen_vol - ref_vol) / ref_vol, 6) if ref_vol > 1e-9 else 0.0

    gen_bbox = gen_meas.get("bbox", {}) if isinstance(gen_meas.get("bbox"), dict) else {}
    ref_bbox = ref_summary.get("bbox", {}) if isinstance(ref_summary.get("bbox"), dict) else {}
    bbox_delta_mm = {
        "length_mm": round(
            float(gen_bbox.get("xsize", 0.0)) - float(ref_bbox.get("xsize", 0.0)), 4
        ),
        "width_mm": round(float(gen_bbox.get("ysize", 0.0)) - float(ref_bbox.get("ysize", 0.0)), 4),
        "height_mm": round(
            float(gen_bbox.get("zsize", 0.0)) - float(ref_bbox.get("zsize", 0.0)), 4
        ),
    }
    max_axis_error = max(abs(v) for v in bbox_delta_mm.values())

    shape_diff: dict[str, Any] = {}
    if hasattr(backend, "compare_parts"):
        try:
            shape_diff = backend.compare_parts(generated_name, ref_name, kind="shape")
        except Exception:  # noqa: BLE001
            shape_diff = {}

    within_tolerance = vol_rel_error <= 0.005 and max_axis_error <= 0.05
    return {
        "reference_file": Path(reference_step_path).name,
        "units": "mm",
        "generated_volume_mm3": round(gen_vol, 4),
        "reference_volume_mm3": round(ref_vol, 4),
        "volume_delta_mm3": vol_delta,
        "volume_relative_error": vol_rel_error,
        "bbox_delta_mm": bbox_delta_mm,
        "within_tolerance": within_tolerance,
        "shape_diff": shape_diff,
    }


def build_example_design_spec(recipe_id: str) -> dict[str, Any]:
    """Return a ready-to-run, schema-validated DesignSpec v0.1 for any registered recipe."""
    from opencad_generation.recipes import _REGISTRY

    recipe = _REGISTRY.get(recipe_id)
    if recipe is None:
        raise KeyError(f"unknown recipe_id: {recipe_id!r}")

    import importlib

    mod_name = recipe_id.split("/")[0].replace("-", "_")
    mod = importlib.import_module(f"opencad_generation.recipes.{mod_name}")
    defaults: dict[str, float] = mod.default_parameters()
    family = sorted(recipe.families)[0]
    design_id = f"example-{mod_name.replace('_', '-')}"

    parameters = [
        _param_def(name, f"{name.replace('_', ' ').capitalize()}", val)
        for name, val in defaults.items()
    ]
    first_param = next(iter(defaults))
    target = recipe.assembly_target or mod_name

    # Recipe-specific accurate assertions at default_parameters()
    if recipe_id == "bracket/0.1":
        assertions: list[dict[str, Any]] = [
            {
                "assertion": "bounding_box",
                "length_mm": defaults["length"],
                "width_mm": defaults["width"],
                "height_mm": defaults["thickness"],
            },
            {"assertion": "wall_thickness", "thickness_mm": defaults["thickness"]},
            {"assertion": "hole_count", "count": 2},
            {"assertion": "hole_diameter", "diameter_mm": defaults["hole_diameter"]},
            {"assertion": "hole_spacing", "spacing_mm": defaults["hole_center_spacing"]},
        ]
    elif recipe_id == "spacer-adapter/0.1":
        assertions = [
            {
                "assertion": "bounding_box",
                "length_mm": defaults["outer_diameter"],
                "width_mm": defaults["outer_diameter"],
                "height_mm": defaults["length"],
            },
            {"assertion": "hole_count", "count": 1},
            {"assertion": "hole_diameter", "diameter_mm": defaults["inner_diameter"]},
        ]
    elif recipe_id == "mounting-plate/0.1":
        assertions = [
            {
                "assertion": "bounding_box",
                "length_mm": defaults["length"],
                "width_mm": defaults["width"],
                "height_mm": defaults["thickness"],
            },
            {"assertion": "hole_count", "count": 4},
            {"assertion": "hole_diameter", "diameter_mm": defaults["hole_diameter"]},
        ]
    elif recipe_id == "flange/0.1":
        assertions = [
            {
                "assertion": "bounding_box",
                "length_mm": defaults["outer_diameter"],
                "width_mm": defaults["outer_diameter"],
                "height_mm": defaults["thickness"],
            },
            {"assertion": "hole_count", "count": int(defaults["bolt_hole_count"]) + 1},
        ]
    elif recipe_id == "pulley/0.1":
        assertions = [
            {
                "assertion": "bounding_box",
                "length_mm": defaults["outer_diameter"],
                "width_mm": defaults["outer_diameter"],
                "height_mm": defaults["width"],
            },
            {"assertion": "hole_count", "count": 1},
            {"assertion": "hole_diameter", "diameter_mm": defaults["bore_diameter"]},
        ]
    elif recipe_id == "device-stand/0.1":
        assertions = [
            {
                "assertion": "bounding_box",
                "length_mm": defaults["base_length"],
                "width_mm": defaults["base_width"],
                "height_mm": defaults["base_thickness"] + defaults["back_height"],
            },
        ]
    elif recipe_id == "electronics-enclosure/0.1":
        assertions = [
            {
                "assertion": "bounding_box",
                "length_mm": defaults["outer_length"],
                "width_mm": defaults["outer_width"],
                "height_mm": defaults["outer_height"],
            },
        ]
    elif recipe_id == "phone-case/0.1":
        inner_w = defaults["phone_width"] + 2.0 * defaults["clearance"]
        inner_h = defaults["phone_height"] + 2.0 * defaults["clearance"]
        outer_w = round(inner_w + 2.0 * defaults["wall_thickness"], 4)
        outer_h = round(inner_h + 2.0 * defaults["wall_thickness"], 4)
        total_t = round(
            defaults["back_thickness"]
            + defaults["phone_depth"]
            + 2.0 * defaults["clearance"]
            + defaults["lip_height"],
            4,
        )
        assertions = [
            {
                "assertion": "bounding_box",
                "length_mm": outer_w,
                "width_mm": outer_h,
                "height_mm": total_t,
            },
        ]
    elif recipe_id in {"table/0.1", "table-assembly/0.1"}:
        assertions = [
            {
                "assertion": "bounding_box",
                "length_mm": defaults["length"],
                "width_mm": defaults["width"],
                "height_mm": defaults["height"],
            },
            {"assertion": "component_count", "name_prefix": "leg_", "count": 4},
        ]
    elif recipe_id == "enclosure-lid/0.1":
        assertions = [
            {
                "assertion": "bounding_box",
                "length_mm": defaults["outer_length"],
                "width_mm": defaults["outer_width"],
                "height_mm": defaults["outer_height"] + defaults["lid_thickness"],
            },
            {"assertion": "component_present", "target_component": "lid"},
        ]
    elif recipe_id == "shaft-pulley/0.1":
        assertions = [
            {
                "assertion": "bounding_box",
                "length_mm": defaults["pulley_outer_diameter"],
                "width_mm": defaults["pulley_outer_diameter"],
                "height_mm": defaults["shaft_length"],
            },
            {"assertion": "component_present", "target_component": "shaft"},
            {"assertion": "component_present", "target_component": "pulley"},
        ]
    elif recipe_id == "fan-assembly/0.1":
        assertions = [
            {
                "assertion": "component_count",
                "name_prefix": "blade_",
                "count": int(defaults["blade_count"]),
            },
            {"assertion": "component_present", "target_component": "front_guard"},
            {"assertion": "component_present", "target_component": "rear_guard"},
            {
                "assertion": "angular_spacing",
                "target_prefix": "blade_",
                "degrees": round(360.0 / defaults["blade_count"], 4),
            },
        ]
    elif recipe_id == "cyberdeck-enclosure/0.1":
        assertions = [
            {"assertion": "component_present", "target_component": "base_body"},
            {"assertion": "component_present", "target_component": "cooling_lid"},
            {"assertion": "component_present", "target_component": "fan_guard"},
            {"assertion": "component_present", "target_component": "heatsink"},
        ]
    else:
        assertions = [{"assertion": "component_present", "target_component": target}]

    spec_dict = {
        "schema_version": "cadforge.design-spec/0.1",
        "design_id": design_id,
        "units": "mm",
        "family": family,
        "description": recipe.description or f"Parametric {family} model",
        "parameters": parameters,
        "components": [
            {
                "component_id": target,
                "kind": "panel",
                "quantity": 1,
                "parameter_refs": [first_param],
            }
        ],
        "assertions": assertions,
        "outputs": {"step": True, "stl": True, "preview_svg": True},
    }
    DesignSpec.model_validate(spec_dict)
    return spec_dict


__all__ = [
    "CadInspectionReport",
    "build_example_design_spec",
    "compare_with_reference_step",
    "draft_design_spec_from_observation",
    "inspect_cad_file",
]
