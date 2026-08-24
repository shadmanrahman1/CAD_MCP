"""PHONE-CASE v0.1 recipe: recessed-pocket case with camera cutout.

Construction (axis-aligned, robust): outer rounded-ish body; a device pocket
carved from the top face leaves a back slab plus raised front lip (the device
sits recessed below the rim); a camera aperture is cut through the back slab
at a configurable position. The pocket and camera cutters are registered as
named parts so their produced dimensions are kernel-verified.
"""

from __future__ import annotations

from opencad_designspec.spec import DesignSpec

from opencad_generation.errors import GenerationError, GenerationErrorCode
from opencad_generation.recipes import Recipe, register

RECIPE_ID = "phone-case/0.1"

_PARAMETER_NAMES = (
    "phone_width",
    "phone_height",
    "phone_depth",
    "clearance",
    "wall_thickness",
    "back_thickness",
    "lip_height",
    "camera_width",
    "camera_height",
    "camera_offset_y",
)


def default_parameters() -> dict[str, float]:
    return {
        "phone_width": 76.0,
        "phone_height": 160.0,
        "phone_depth": 8.0,
        "clearance": 0.4,
        "wall_thickness": 2.0,
        "back_thickness": 2.0,
        "lip_height": 1.2,
        "camera_width": 26.0,
        "camera_height": 26.0,
        "camera_offset_y": 55.0,
    }


def check_feasible(values: dict[str, float]) -> None:
    missing = [name for name in _PARAMETER_NAMES if name not in values]
    if missing:
        raise _infeasible(f"phone case parameters are incomplete: {', '.join(missing)}")
    if values["clearance"] < 0.0 or values["wall_thickness"] <= 0.0:
        raise _infeasible("clearance must be >= 0 and wall thickness positive")
    if values["back_thickness"] <= 0.0 or values["lip_height"] <= 0.0:
        raise _infeasible("back thickness and lip height must be positive")
    inner_w = values["phone_width"] + 2.0 * values["clearance"]
    outer_w = inner_w + 2.0 * values["wall_thickness"]
    total_t = (
        values["back_thickness"]
        + values["phone_depth"]
        + 2.0 * values["clearance"]
        + values["lip_height"]
    )
    if values["camera_width"] <= 0.0 or values["camera_height"] <= 0.0:
        raise _infeasible("camera cutout dimensions must be positive")
    if values["camera_width"] >= inner_w:
        raise _infeasible("camera cutout wider than the case interior")
    cam_top = values["camera_offset_y"] + values["camera_height"] / 2.0
    if cam_top > values["phone_height"] / 2.0 - 2.0 * values["wall_thickness"]:
        raise _infeasible("camera cutout escapes the upper wall region")
    if total_t > outer_w * 0.9:
        raise _infeasible("case proportions are not manufacturable in v0.1")


def build_source(spec: DesignSpec, values: dict[str, float]) -> str:
    check_feasible(values)
    lines = [
        "from build123d import *",
        "",
        f"PHONE_W = {values['phone_width']!r}",
        f"PHONE_H = {values['phone_height']!r}",
        f"PHONE_D = {values['phone_depth']!r}",
        f"CLEARANCE = {values['clearance']!r}",
        f"WALL_T = {values['wall_thickness']!r}",
        f"BACK_T = {values['back_thickness']!r}",
        f"LIP_H = {values['lip_height']!r}",
        f"CAM_W = {values['camera_width']!r}",
        f"CAM_H = {values['camera_height']!r}",
        f"CAM_OFFSET_Y = {values['camera_offset_y']!r}",
        "",
        "INNER_W = PHONE_W + 2 * CLEARANCE",
        "INNER_H = PHONE_H + 2 * CLEARANCE",
        "OUTER_W = INNER_W + 2 * WALL_T",
        "OUTER_H = INNER_H + 2 * WALL_T",
        "POCKET_DEPTH = PHONE_D + 2 * CLEARANCE + LIP_H",
        "CASE_TOTAL_T = BACK_T + POCKET_DEPTH",
        "",
        "case_body = Pos(0, 0, CASE_TOTAL_T / 2) * Box(",
        "    OUTER_W, OUTER_H, CASE_TOTAL_T",
        ")",
        "",
        "pocket = Box(INNER_W, INNER_H, POCKET_DEPTH + 2.0)",
        "pocket = Pos(0, 0, BACK_T + (POCKET_DEPTH + 2.0) / 2) * pocket",
        "show(pocket, name='device_pocket')",
        "case_body = case_body - pocket",
        "",
        "cam_cutter = Box(CAM_W, CAM_H, BACK_T + 2.0)",
        "cam_z = BACK_T / 2 - 0.5",
        "cam_y = PHONE_H / 2 - CAM_OFFSET_Y",
        "cam_cutter = Pos(0, cam_y, cam_z) * cam_cutter",
        "show(cam_cutter, name='camera_cutout')",
        "case_body = case_body - cam_cutter",
        "show(case_body, name='case_body')",
        "_cadforge_parts = {",
        "    'case_body': case_body,",
        "    'device_pocket': pocket,",
        "    'camera_cutout': cam_cutter,",
        "}",
        "result = 'cadforge-phone-case-built'",
    ]
    return "\n".join(lines)


def expected_volume(values: dict[str, float]) -> float:
    inner_w = values["phone_width"] + 2.0 * values["clearance"]
    inner_h = values["phone_height"] + 2.0 * values["clearance"]
    outer_w = inner_w + 2.0 * values["wall_thickness"]
    outer_h = inner_h + 2.0 * values["wall_thickness"]
    pocket_depth = values["phone_depth"] + 2.0 * values["clearance"] + values["lip_height"]
    total_t = values["back_thickness"] + pocket_depth
    outer_v = outer_w * outer_h * total_t
    pocket_v = inner_w * inner_h * pocket_depth
    cam_v = values["camera_width"] * values["camera_height"] * values["back_thickness"]
    return outer_v - pocket_v - cam_v


def expected_parts() -> tuple[str, ...]:
    return ("case_body", "device_pocket", "camera_cutout")


def _infeasible(reason: str) -> GenerationError:
    return GenerationError(GenerationErrorCode.RECIPE_INFEASIBLE, reason)


register(
    Recipe(
        recipe_id=RECIPE_ID,
        families=frozenset({"phone_case"}),
        build_source=build_source,
        assembly_target="case_body",
        parts=("case_body", "device_pocket", "camera_cutout"),
        volume_of=expected_volume,
        version="0.1",
        description="Phone case with raised lip and camera cutout.",
        license="MIT",
    )
)
