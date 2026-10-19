"""Pure-Python 3D shaded orthographic PNG renderer for STL meshes and multi-part assemblies.

Uses only the Python standard library (`math`, `struct`, `zlib`) so preview
generation succeeds deterministically in headless environments without OpenGL
or extra third-party dependencies.
"""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

from opencad_generation.printability import Triangle3D, parse_stl_triangles

ColoredMesh = tuple[list[Triangle3D], tuple[float, float, float]]


def _write_rgb_png(path: Path, width: int, height: int, rgb_buffer: bytearray) -> None:
    """Encode an RGB8 bytearray (width * height * 3) as a standard PNG file."""
    raw_rows = bytearray()
    stride = width * 3
    for y in range(height):
        raw_rows.append(0)  # Filter type 0 (None)
        row_start = y * stride
        raw_rows.extend(rgb_buffer[row_start : row_start + stride])

    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag)
        crc = zlib.crc32(data, crc) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    compressed = zlib.compress(bytes(raw_rows), level=6)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", compressed)
        + _chunk(b"IEND", b"")
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png_bytes)


def _project_point(
    pt: tuple[float, float, float],
    view: str,
) -> tuple[float, float, float]:
    """Project 3D point (x, y, z) into camera space (u, v, depth)."""
    x, y, z = pt
    v_name = view.lower()
    if v_name in {"front", "xz"}:
        return (x, z, -y)
    if v_name in {"top", "xy"}:
        return (x, y, z)
    if v_name in {"right", "side", "yz"}:
        return (y, z, x)
    # Default: isometric view (azimuth -45 deg, elevation 35.264 deg)
    az = math.radians(-45.0)
    el = math.radians(35.26438968)
    ca, sa = math.cos(az), math.sin(az)
    ce, se = math.cos(el), math.sin(el)
    rx = x * ca - y * sa
    ry = x * sa + y * ca
    u = rx
    v = -ry * se + z * ce
    depth = ry * ce + z * se
    return (u, v, depth)


def render_meshes_to_png(
    meshes: list[ColoredMesh],
    output_path: Path,
    *,
    view: str = "isometric",
    width: int = 360,
    height: int = 270,
    bg_rgb: tuple[int, int, int] = (20, 23, 28),
) -> Path:
    """Render one or more colored triangle meshes to a shaded PNG image."""
    rgb_buf = bytearray(width * height * 3)
    bg_r, bg_g, bg_b = bg_rgb
    for idx in range(0, len(rgb_buf), 3):
        rgb_buf[idx] = bg_r
        rgb_buf[idx + 1] = bg_g
        rgb_buf[idx + 2] = bg_b

    z_buf = [-1e30] * (width * height)

    # Collect projected triangles with shaded RGB color
    projected_tris: list[
        tuple[
            tuple[float, float, float],
            tuple[float, float, float],
            tuple[float, float, float],
            tuple[int, int, int],
        ]
    ] = []

    light_dir = (0.45, -0.55, 0.703)
    min_u, max_u = 1e30, -1e30
    min_v, max_v = 1e30, -1e30

    for triangles, base_color in meshes:
        br, bg_c, bb = base_color
        # Decimate smoothly only if a single mesh exceeds 120,000 triangles
        step = max(1, len(triangles) // 120000)
        for v1, v2, v3 in triangles[::step]:
            ux, uy, uz = v2[0] - v1[0], v2[1] - v1[1], v2[2] - v1[2]
            vx, vy, vz = v3[0] - v1[0], v3[1] - v1[1], v3[2] - v1[2]
            nx = uy * vz - uz * vy
            ny = uz * vx - ux * vz
            nz = ux * vy - uy * vx
            norm = math.sqrt(nx * nx + ny * ny + nz * nz)
            if norm <= 1e-12:
                continue
            nx /= norm
            ny /= norm
            nz /= norm

            dot = abs(nx * light_dir[0] + ny * light_dir[1] + nz * light_dir[2])
            shade = 0.32 + 0.68 * min(1.0, dot)
            cr = max(0, min(255, int(br * 255.0 * shade)))
            cg = max(0, min(255, int(bg_c * 255.0 * shade)))
            cb = max(0, min(255, int(bb * 255.0 * shade)))

            p1 = _project_point(v1, view)
            p2 = _project_point(v2, view)
            p3 = _project_point(v3, view)
            for p in (p1, p2, p3):
                if p[0] < min_u:
                    min_u = p[0]
                if p[0] > max_u:
                    max_u = p[0]
                if p[1] < min_v:
                    min_v = p[1]
                if p[1] > max_v:
                    max_v = p[1]
            projected_tris.append((p1, p2, p3, (cr, cg, cb)))

    if not projected_tris:
        _write_rgb_png(output_path, width, height, rgb_buf)
        return output_path

    span_u = max(1e-6, max_u - min_u)
    span_v = max(1e-6, max_v - min_v)
    pad = 0.82
    scale = min((width * pad) / span_u, (height * pad) / span_v)
    cu = 0.5 * (min_u + max_u)
    cv = 0.5 * (min_v + max_v)
    half_w = width * 0.5
    half_h = height * 0.5

    for p1, p2, p3, (cr, cg, cb) in projected_tris:
        x1 = half_w + (p1[0] - cu) * scale
        y1 = half_h - (p1[1] - cv) * scale
        z1 = p1[2]

        x2 = half_w + (p2[0] - cu) * scale
        y2 = half_h - (p2[1] - cv) * scale
        z2 = p2[2]

        x3 = half_w + (p3[0] - cu) * scale
        y3 = half_h - (p3[1] - cv) * scale
        z3 = p3[2]

        bx0 = max(0, int(min(x1, x2, x3)))
        bx1 = min(width - 1, int(math.ceil(max(x1, x2, x3))))
        by0 = max(0, int(min(y1, y2, y3)))
        by1 = min(height - 1, int(math.ceil(max(y1, y2, y3))))
        if bx0 > bx1 or by0 > by1:
            continue

        denom = (y2 - y3) * (x1 - x3) + (x3 - x2) * (y1 - y3)
        if abs(denom) < 1e-6:
            continue
        inv_denom = 1.0 / denom

        for py in range(by0, by1 + 1):
            fy = py + 0.5
            row_offset = py * width
            for px in range(bx0, bx1 + 1):
                fx = px + 0.5
                w1 = ((y2 - y3) * (fx - x3) + (x3 - x2) * (fy - y3)) * inv_denom
                if w1 < -1e-4:
                    continue
                w2 = ((y3 - y1) * (fx - x3) + (x1 - x3) * (fy - y3)) * inv_denom
                if w2 < -1e-4:
                    continue
                w3 = 1.0 - w1 - w2
                if w3 < -1e-4:
                    continue
                pz = w1 * z1 + w2 * z2 + w3 * z3
                idx = row_offset + px
                if pz > z_buf[idx]:
                    z_buf[idx] = pz
                    p_idx = idx * 3
                    # Subtle dark edge outline near triangle boundary for crisp CAD look
                    min_w = min(w1, w2, w3)
                    if min_w < 0.025:
                        rgb_buf[p_idx] = max(0, cr - 28)
                        rgb_buf[p_idx + 1] = max(0, cg - 28)
                        rgb_buf[p_idx + 2] = max(0, cb - 28)
                    else:
                        rgb_buf[p_idx] = cr
                        rgb_buf[p_idx + 1] = cg
                        rgb_buf[p_idx + 2] = cb

    _write_rgb_png(output_path, width, height, rgb_buf)
    return output_path


def render_stl_to_png(
    stl_path: Path,
    output_path: Path,
    *,
    view: str = "isometric",
    color_rgb: tuple[float, float, float] = (0.28, 0.65, 0.92),
    width: int = 360,
    height: int = 270,
) -> Path:
    """Render a single STL file to a shaded PNG view."""
    tris = parse_stl_triangles(stl_path)
    return render_meshes_to_png(
        [(tris, color_rgb)],
        output_path,
        view=view,
        width=width,
        height=height,
    )
