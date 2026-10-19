"""Mathematical 3D printability and DFM analysis for STL meshes.

Computes watertightness, manifold edge topology, surface area, signed volume,
overhang surface ratio (>45 deg from vertical), support requirements, and
estimated PLA filament mass in explicit millimetre and gram units.
"""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Any

Triangle3D = tuple[
    tuple[float, float, float],
    tuple[float, float, float],
    tuple[float, float, float],
]


@dataclass(frozen=True)
class PrintabilityReport:
    """Unit-explicit 3D printability and DFM inspection report."""

    units: str
    triangle_count: int
    watertight: bool
    manifold: bool
    boundary_edge_count: int
    non_manifold_edge_count: int
    surface_area_mm2: float
    volume_mm3: float
    bounding_box_mm: dict[str, float]
    overhang_area_mm2: float
    overhang_ratio: float
    needs_supports: bool
    estimated_filament_grams_pla: float
    recommended_orientation: str
    recommendations: tuple[str, ...]

    def model_dump(self) -> dict[str, Any]:
        return {
            "units": self.units,
            "triangle_count": self.triangle_count,
            "watertight": self.watertight,
            "manifold": self.manifold,
            "boundary_edge_count": self.boundary_edge_count,
            "non_manifold_edge_count": self.non_manifold_edge_count,
            "surface_area_mm2": self.surface_area_mm2,
            "volume_mm3": self.volume_mm3,
            "bounding_box_mm": dict(self.bounding_box_mm),
            "overhang_area_mm2": self.overhang_area_mm2,
            "overhang_ratio": self.overhang_ratio,
            "needs_supports": self.needs_supports,
            "estimated_filament_grams_pla": self.estimated_filament_grams_pla,
            "recommended_orientation": self.recommended_orientation,
            "recommendations": list(self.recommendations),
        }


def parse_stl_triangles(stl_path: Path) -> list[Triangle3D]:
    """Parse binary or ASCII STL file into a list of 3D vertex triples in mm."""
    raw = stl_path.read_bytes()
    if len(raw) >= 84:
        tri_count = struct.unpack("<I", raw[80:84])[0]
        if 84 + tri_count * 50 == len(raw) and tri_count > 0:
            triangles: list[Triangle3D] = []
            offset = 84
            for _ in range(tri_count):
                vals = struct.unpack("<12fH", raw[offset : offset + 50])
                offset += 50
                v1 = (float(vals[3]), float(vals[4]), float(vals[5]))
                v2 = (float(vals[6]), float(vals[7]), float(vals[8]))
                v3 = (float(vals[9]), float(vals[10]), float(vals[11]))
                triangles.append((v1, v2, v3))
            return triangles

    text = raw.decode("utf-8", errors="ignore")
    ascii_tris: list[Triangle3D] = []
    verts: list[tuple[float, float, float]] = []
    for line in text.splitlines():
        parts = line.strip().split()
        if len(parts) >= 4 and parts[0].lower() == "vertex":
            try:
                verts.append((float(parts[1]), float(parts[2]), float(parts[3])))
            except ValueError:
                continue
            if len(verts) == 3:
                ascii_tris.append((verts[0], verts[1], verts[2]))
                verts = []
    return ascii_tris


def _quantize_vertex(v: tuple[float, float, float]) -> tuple[int, int, int]:
    return (round(v[0] * 1000.0), round(v[1] * 1000.0), round(v[2] * 1000.0))


def analyze_stl_printability(stl_path: Path) -> PrintabilityReport:
    """Compute exact mesh topology, overhang ratio, and DFM recommendations."""
    triangles = parse_stl_triangles(stl_path)
    if not triangles:
        return PrintabilityReport(
            units="mm",
            triangle_count=0,
            watertight=False,
            manifold=False,
            boundary_edge_count=0,
            non_manifold_edge_count=0,
            surface_area_mm2=0.0,
            volume_mm3=0.0,
            bounding_box_mm={"length_mm": 0.0, "width_mm": 0.0, "height_mm": 0.0},
            overhang_area_mm2=0.0,
            overhang_ratio=0.0,
            needs_supports=False,
            estimated_filament_grams_pla=0.0,
            recommended_orientation="flat_on_z_min",
            recommendations=("Mesh contains 0 triangles.",),
        )

    xs = [v[0] for tri in triangles for v in tri]
    ys = [v[1] for tri in triangles for v in tri]
    zs = [v[2] for tri in triangles for v in tri]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    min_z, max_z = min(zs), max(zs)

    length_mm = round(max_x - min_x, 4)
    width_mm = round(max_y - min_y, 4)
    height_mm = round(max_z - min_z, 4)

    directed_edges: dict[tuple[tuple[int, int, int], tuple[int, int, int]], int] = {}
    undirected_edges: dict[tuple[tuple[int, int, int], tuple[int, int, int]], int] = {}

    signed_vol_6 = 0.0
    total_area = 0.0
    overhang_area = 0.0
    # Overhang threshold: faces pointing downward at >45 deg from vertical (nz < -cos(45 deg))
    # excluding the build plate contact layer (z <= min_z + 0.45 mm)
    overhang_nz_threshold = -math.cos(math.radians(45.0))
    first_layer_z = min_z + 0.45

    for v1, v2, v3 in triangles:
        signed_vol_6 += (
            v1[0] * (v2[1] * v3[2] - v2[2] * v3[1])
            - v1[1] * (v2[0] * v3[2] - v2[2] * v3[0])
            + v1[2] * (v2[0] * v3[1] - v2[1] * v3[0])
        )

        ux, uy, uz = v2[0] - v1[0], v2[1] - v1[1], v2[2] - v1[2]
        vx, vy, vz = v3[0] - v1[0], v3[1] - v1[1], v3[2] - v1[2]
        cx = uy * vz - uz * vy
        cy = uz * vx - ux * vz
        cz = ux * vy - uy * vx
        norm = math.sqrt(cx * cx + cy * cy + cz * cz)
        tri_area = 0.5 * norm
        total_area += tri_area

        if norm > 1e-12:
            nz = cz / norm
            tri_min_z = min(v1[2], v2[2], v3[2])
            if nz < overhang_nz_threshold and tri_min_z > first_layer_z:
                overhang_area += tri_area

        q1 = _quantize_vertex(v1)
        q2 = _quantize_vertex(v2)
        q3 = _quantize_vertex(v3)
        if q1 == q2 or q2 == q3 or q3 == q1:
            continue
        for a, b in ((q1, q2), (q2, q3), (q3, q1)):
            directed_edges[(a, b)] = directed_edges.get((a, b), 0) + 1
            undir = (a, b) if a <= b else (b, a)
            undirected_edges[undir] = undirected_edges.get(undir, 0) + 1

    boundary_edges = sum(1 for count in undirected_edges.values() if count == 1)
    non_manifold_edges = sum(1 for count in undirected_edges.values() if count > 2)
    opposite_matched = all(
        directed_edges.get((b, a), 0) == count for (a, b), count in directed_edges.items()
    )
    watertight = boundary_edges == 0 and non_manifold_edges == 0 and opposite_matched
    manifold = non_manifold_edges == 0

    volume_mm3 = round(abs(signed_vol_6) / 6.0, 4)
    surface_area_mm2 = round(total_area, 4)
    overhang_area_mm2 = round(overhang_area, 4)
    overhang_ratio = round(overhang_area / total_area, 4) if total_area > 0.0 else 0.0
    needs_supports = overhang_ratio > 0.03 and overhang_area_mm2 > 25.0

    # Estimate PLA filament mass assuming ~35% effective shell+infill density of solid volume
    # (or 100% for thin-walled parts where surface-to-volume ratio is high)
    shell_vol_est = min(volume_mm3, surface_area_mm2 * 1.2 + volume_mm3 * 0.25)
    pla_grams = round((shell_vol_est / 1000.0) * 1.24, 2)

    recs: list[str] = []
    if watertight and manifold:
        recs.append("Mesh is watertight and manifold; ready for direct slicing.")
    else:
        recs.append(
            f"Mesh has {boundary_edges} boundary edges and {non_manifold_edges} "
            "non-manifold edges; enable slicer mesh repair."
        )
    if needs_supports:
        recs.append(
            f"Overhang surface is {overhang_ratio * 100.0:.1f}% ({overhang_area_mm2:.1f} mm^2); "
            "enable tree or snug supports for overhangs >45 deg."
        )
    else:
        recs.append("Minimal overhangs detected; printable without support material.")

    return PrintabilityReport(
        units="mm",
        triangle_count=len(triangles),
        watertight=watertight,
        manifold=manifold,
        boundary_edge_count=boundary_edges,
        non_manifold_edge_count=non_manifold_edges,
        surface_area_mm2=surface_area_mm2,
        volume_mm3=volume_mm3,
        bounding_box_mm={
            "length_mm": length_mm,
            "width_mm": width_mm,
            "height_mm": height_mm,
        },
        overhang_area_mm2=overhang_area_mm2,
        overhang_ratio=overhang_ratio,
        needs_supports=needs_supports,
        estimated_filament_grams_pla=pla_grams,
        recommended_orientation="flat_on_z_min",
        recommendations=tuple(recs),
    )
