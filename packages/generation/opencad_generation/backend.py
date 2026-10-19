"""CADForge generation backend boundary and the pinned build123d-mcp adapter."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from opencad_generation.errors import GenerationError, GenerationErrorCode
from opencad_generation.sidecar import SidecarConfig, SidecarProcessController

UPSTREAM_PIN = "af2abe9a11831bb37fba5bb99577d7435f7194f3"
BACKEND_NAME = "build123d-mcp"
WARMUP_SOURCE = "from build123d import *\nresult = 'cadforge-warm'"

_OBSERVATION_SNIPPET_TEMPLATE = """
import json as _json
_out = {{"parts": {{}}, "holes": [], "holes_error": False}}
for _name in {targets!r}:
    _shape = _cadforge_parts[_name]
    _bb = _shape.bounding_box()
    _c = _bb.center()
    _out["parts"][_name] = {{
        "size": [float(_bb.size.X), float(_bb.size.Y), float(_bb.size.Z)],
        "volume": float(_shape.volume),
        "center": [float(_c.X), float(_c.Y), float(_c.Z)],
    }}
for _name in {targets!r}:
    _shape = _cadforge_parts[_name]
    try:
        from build123d import GeomType as _cadforge_geom_type

        _cyl = {{}}
        for _f in _shape.faces().filter_by(_cadforge_geom_type.CYLINDER):
            try:
                _r = float(_f.radius)
            except Exception:
                continue
            if _r <= 0.0:
                continue
            _key = repr(_r)
            if _key in _cyl:
                _cyl[_key][1] += 1
            else:
                _cyl[_key] = [_r, 1]
        _out["parts"][_name]["cylinders"] = [
            {{"radius_mm": _v[0], "face_count": _v[1]}}
            for _k, _v in sorted(_cyl.items(), key=lambda _kv: _kv[1][0])
        ][:32]
    except Exception:
        pass
try:
    for _h in find_holes(_cadforge_parts[{hole_target!r}]):
        _loc = _h.location
        _out["holes"].append({{
            "part": {hole_target!r},
            "diameter": float(_h.diameter),
            "center": [float(_loc[0]), float(_loc[1]), float(_loc[2])],
        }})
except Exception:
    _out["holes_error"] = True
print("@CADFORGE_OBS@" + _json.dumps(_out))
result = "observed"
"""

_BUILD123D_VERSION = re.compile(r"build123d[\"'= :]+([0-9][0-9A-Za-z.\-]*)")


class GenerationBackend(Protocol):
    """CADForge-owned generation boundary; no upstream concepts leak through."""

    def start(self) -> None: ...

    def warmup(self) -> None: ...

    def health(self) -> bool: ...

    def close(self) -> None: ...


@dataclass(frozen=True)
class BackendVersions:
    backend_name: str
    upstream_pin: str
    build123d_version: str
    ocp_version: str


@dataclass(frozen=True)
class BackendGeneration:
    part_names: tuple[str, ...]
    measurements_by_part: dict[str, dict[str, float]]
    volume_by_part: dict[str, float]
    backend_valid: bool
    validation_summary: str
    gate_depth_note: str


def classify_tool_failure(text: str) -> GenerationError:
    lowered = text.strip().lower()
    if "securityerror" in lowered:
        return GenerationError(
            GenerationErrorCode.SOURCE_SECURITY_REFUSAL,
            "generated source was refused by the execution sandbox",
        )
    if "syntaxerror" in lowered:
        return GenerationError(
            GenerationErrorCode.SOURCE_SYNTAX, "generated source failed to parse"
        )
    return GenerationError(
        GenerationErrorCode.SOURCE_EXECUTION_FAILED,
        "generated source did not execute successfully",
    )


def _embedded_json(text: str) -> dict[str, Any]:
    decoder = json.JSONDecoder()
    for index, character in enumerate(text):
        if character == "{":
            try:
                parsed, _ = decoder.raw_decode(text[index:])
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict):
                return parsed
    raise GenerationError(
        GenerationErrorCode.MEASUREMENT_PARSE_FAILED,
        "backend measurement payload was not parseable",
    )


_DIMENSION_KEY_CANDIDATES = {
    "length": ("xsize", "x_size", "size_x", "dx", "dim_x", "length"),
    "width": ("ysize", "y_size", "size_y", "dy", "dim_y", "width"),
    "height": ("zsize", "z_size", "size_z", "dz", "dim_z", "height"),
}


def _extract_dimensions(payload: dict[str, Any]) -> dict[str, float]:
    sources: list[dict[str, Any]] = [payload]
    for nested_key in ("bounding_box", "bbox", "dimensions", "sizes"):
        nested = payload.get(nested_key)
        if isinstance(nested, dict):
            sources.append(nested)
    dims: dict[str, float] = {}
    lowered_maps = [{str(k).lower(): v for k, v in source.items()} for source in sources]
    for axis, candidates in _DIMENSION_KEY_CANDIDATES.items():
        for lowered in lowered_maps:
            resolved: float | None = None
            for candidate in candidates:
                value = lowered.get(candidate)
                if isinstance(value, int | float) and not isinstance(value, bool):
                    resolved = float(value)
                    break
            if resolved is None and axis == "length":
                resolved = _span(lowered, "x")
            elif resolved is None and axis == "width":
                resolved = _span(lowered, "y")
            elif resolved is None and axis == "height":
                resolved = _span(lowered, "z")
            if resolved is not None:
                dims[axis] = resolved
                break
    return dims


def _span(lowered: dict[str, Any], axis: str) -> float | None:
    minimum = lowered.get(f"{axis}min")
    maximum = lowered.get(f"{axis}max")
    if (
        isinstance(minimum, int | float)
        and not isinstance(minimum, bool)
        and isinstance(maximum, int | float)
        and not isinstance(maximum, bool)
    ):
        return abs(float(maximum) - float(minimum))
    return None


class Build123dMcpBackend:
    """Adapter over one owned sidecar process; CADForge concepts only."""

    def __init__(self, config: SidecarConfig) -> None:
        self._config = config
        self._controller: SidecarProcessController | None = None
        self._versions: BackendVersions | None = None

    @property
    def versions(self) -> BackendVersions | None:
        return self._versions

    def start(self) -> None:
        if self._controller is not None:
            self._controller.close()
            self._controller = None
        self._controller = SidecarProcessController(self._config)
        try:
            self._controller.start()
        except GenerationError:
            self._controller = None
            raise
        raw = self._controller.call_tool("version", {}, timeout_s=60.0)
        build123d = _BUILD123D_VERSION.search(raw)
        self._versions = BackendVersions(
            backend_name=BACKEND_NAME,
            upstream_pin=UPSTREAM_PIN,
            build123d_version=build123d.group(1) if build123d else "unknown",
            ocp_version=self._detect_ocp_version(),
        )

    def _detect_ocp_version(self) -> str:
        site_packages = self._config.executable.parent.parent / "Lib" / "site-packages"
        if not site_packages.is_dir():
            return "unknown"
        for entry in sorted(site_packages.glob("cadquery*ocp*.dist-info")):
            return entry.name.split("-")[1].removesuffix(".dist")
        for entry in sorted(site_packages.glob("*ocp*.dist-info")):
            return entry.name.split("-")[1].removesuffix(".dist")
        return "unknown"

    def warmup(self) -> None:
        controller = self._require_controller()
        controller.warmup(WARMUP_SOURCE)

    def health(self) -> bool:
        return self._controller is not None and self._controller.alive

    def run_source(self, source: str) -> str:
        """Execute source in the session; classify typed refusals; return output."""
        controller = self._require_controller()
        text = controller.call_tool(
            "execute",
            {"code": source},
            timeout_s=self._config.request_timeout_s,
        )
        stripped = text.strip().lower()
        if stripped.startswith("error") or stripped.startswith("securityerror"):
            raise classify_tool_failure(text)
        return text

    def measure_part(self, name: str) -> dict[str, Any]:
        controller = self._require_controller()
        text = controller.call_tool(
            "measure", {"object_name": name}, timeout_s=self._config.request_timeout_s
        )
        return _embedded_json(text)

    def validate_part(self, name: str) -> tuple[bool, str]:
        controller = self._require_controller()
        text = controller.call_tool(
            "validate", {"object_name": name}, timeout_s=self._config.request_timeout_s
        )
        passed = "pass" in text.lower() and "fail" not in text.lower()
        payload = _embedded_json(text)
        gate_passes = payload.get("passes_gate")
        if isinstance(gate_passes, bool):
            passed = gate_passes
        notes: list[str] = []
        if isinstance(gate_passes, bool):
            notes.append(f"gate_passes_gate={str(gate_passes).lower()}")
        mesh_check = payload.get("mesh_check")
        if isinstance(mesh_check, str):
            notes.append(f"mesh_check={mesh_check}")
        for key in ("skipped", "skipped_checks"):
            value = payload.get(key)
            if value:
                notes.append(f"skipped={json.dumps(value, ensure_ascii=True)[:200]}")
        warnings = payload.get("warnings")
        if isinstance(warnings, list) and warnings:
            rendered = "; ".join(str(item) for item in warnings[:5])
            notes.append(f"warnings={rendered[:200]}")
        note = "; ".join(notes) if notes else "gate_report_unparsed"
        return passed, note

    def export_artifact(self, name: str, path: Path, fmt: str) -> Path:
        controller = self._require_controller()
        absolute = Path(path)
        if not absolute.is_absolute():
            raise GenerationError(
                GenerationErrorCode.WORKSPACE_ESCAPE,
                "export paths must be resolved absolutes under the workspace",
            )
        controller.call_tool(
            "export",
            {"filename": str(absolute), "format": fmt, "object_name": name},
            timeout_s=self._config.request_timeout_s,
        )
        if not absolute.exists():
            raise GenerationError(
                GenerationErrorCode.ARTIFACT_MISSING,
                f"backend reported success but {fmt.upper()} artifact is absent",
            )
        return absolute

    def observe(self, targets: tuple[str, ...], hole_target: str) -> Any:
        """One deduplicated kernel observation pass over named generated parts."""
        from opencad_generation.observations import (
            BoundingBoxObservation,
            GeometryObservations,
            HoleObservation,
            VolumeObservation,
        )

        snippet = _OBSERVATION_SNIPPET_TEMPLATE.format(
            targets=list(targets), hole_target=hole_target
        )
        text = self.run_source(snippet)
        marker_line = next((line for line in text.splitlines() if "@CADFORGE_OBS@" in line), None)
        if marker_line is None:
            raise GenerationError(
                GenerationErrorCode.MEASUREMENT_PARSE_FAILED,
                "observation payload was not produced by the kernel session",
            )
        try:
            payload = json.loads(marker_line.split("@CADFORGE_OBS@", 1)[1])
        except json.JSONDecodeError as exc:
            raise GenerationError(
                GenerationErrorCode.MEASUREMENT_PARSE_FAILED,
                "observation payload JSON was malformed",
            ) from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("parts"), dict):
            raise GenerationError(
                GenerationErrorCode.MEASUREMENT_PARSE_FAILED,
                "observation payload shape is invalid",
            )
        bounding: dict[str, Any] = {}
        volumes: dict[str, Any] = {}
        for name, part in payload["parts"].items():
            try:
                bounding[name] = BoundingBoxObservation.from_payload(name, part)
                volumes[name] = VolumeObservation.from_payload(name, part)
            except (KeyError, TypeError, ValueError) as exc:
                raise GenerationError(
                    GenerationErrorCode.MEASUREMENT_PARSE_FAILED,
                    f"kernel observation for {name!r} was malformed",
                ) from exc
        holes: list[Any] = []
        for item in payload["holes"]:
            try:
                holes.append(HoleObservation.from_payload(item))
            except (KeyError, TypeError, ValueError) as exc:
                raise GenerationError(
                    GenerationErrorCode.MEASUREMENT_PARSE_FAILED,
                    "a hole observation record was malformed",
                ) from exc
        valid, note = self.validate_part(hole_target)
        from opencad_generation.observations import CylinderCensusEntry

        cylinders: dict[str, Any] = {}
        for name, part in payload["parts"].items():
            entries = part.get("cylinders")
            if not isinstance(entries, list):
                continue
            parsed: list[Any] = []
            for item in entries:
                try:
                    parsed.append(CylinderCensusEntry.from_payload(item))
                except (KeyError, TypeError, ValueError) as exc:
                    raise GenerationError(
                        GenerationErrorCode.MEASUREMENT_PARSE_FAILED,
                        f"cylinder census for {name!r} was malformed",
                    ) from exc
            cylinders[name] = tuple(parsed)
        return GeometryObservations(
            bounding_boxes=bounding,
            volumes=volumes,
            holes=tuple(holes),
            part_names=tuple(payload["parts"]),
            backend_valid=valid,
            validity_note=note,
            holes_error=bool(payload.get("holes_error")),
            cylinders=cylinders,
        )

    def render(
        self,
        object_name: str,
        view: str,
        destination: Path,
    ) -> Path:
        """Render one named target via upstream render_view into the workspace.

        Returns the actual produced file (png, or the documented headless svg
        fallback). Raises PREVIEW_FAILURE when nothing usable was produced.
        """
        controller = self._require_controller()
        requested = Path(destination)
        if not requested.is_absolute():
            raise GenerationError(
                GenerationErrorCode.WORKSPACE_ESCAPE,
                "preview paths must be resolved absolutes under the workspace",
            )
        fmt = "png" if requested.suffix.lower() == ".png" else "svg"
        stem = requested.with_suffix("")
        for stale in (requested, stem.with_suffix(".png"), stem.with_suffix(".svg")):
            try:
                stale.unlink(missing_ok=True)
            except OSError:
                pass
        text = controller.call_tool(
            "render_view",
            {
                "direction": view,
                "objects": object_name,
                "format": fmt,
                "save_to": str(stem),
                "mode": "3d",
            },
            timeout_s=self._config.request_timeout_s,
        )
        del text
        candidates = (
            requested,
            stem.with_suffix(".png"),
            stem.with_suffix(".svg"),
        )
        for candidate in candidates:
            if candidate.exists() and candidate.stat().st_size > 0:
                return candidate
        raise GenerationError(
            GenerationErrorCode.PREVIEW_FAILURE,
            f"render_view produced no usable artifact for view {view!r}",
        )

    def close(self) -> None:
        if self._controller is not None:
            self._controller.close()
            self._controller = None

    def generate_parts(
        self,
        source: str,
        expected_parts: tuple[str, ...],
        exports: tuple[tuple[str, Path, str], ...],
        validation_target: str | None = None,
    ) -> BackendGeneration:
        """Execute parameterized source, then census/measure/validate/export named parts."""
        self.run_source(source)
        part_names, measurements, volumes = self._census(expected_parts)
        target = validation_target or part_names[-1]
        valid, note = self.validate_part(target)
        for name, path, fmt in exports:
            self.export_artifact(name, path, fmt)
        return BackendGeneration(
            part_names=part_names,
            measurements_by_part=measurements,
            volume_by_part=volumes,
            backend_valid=valid,
            validation_summary=note,
            gate_depth_note="in_process_mode_gate_depth_recorded_in_validation_summary",
        )

    def _census(
        self,
        expected: tuple[str, ...],
    ) -> tuple[tuple[str, ...], dict[str, dict[str, float]], dict[str, float]]:
        present: list[str] = []
        measurements: dict[str, dict[str, float]] = {}
        volumes: dict[str, float] = {}
        for name in expected:
            try:
                payload = self.measure_part(name)
            except GenerationError as exc:
                if exc.code in {
                    GenerationErrorCode.MEASUREMENT_PARSE_FAILED,
                    GenerationErrorCode.SIDECAR_TIMEOUT,
                    GenerationErrorCode.SIDECAR_DIED,
                    GenerationErrorCode.BACKEND_UNAVAILABLE,
                }:
                    raise
                continue
            dims = _extract_dimensions(payload)
            measured_volume = payload.get("volume")
            present.append(name)
            measurements[name] = dims
            if isinstance(measured_volume, int | float) and not isinstance(measured_volume, bool):
                volumes[name] = float(measured_volume)
        if len(present) != len(expected):
            missing = sorted(set(expected) - set(present))
            raise GenerationError(
                GenerationErrorCode.ARTIFACT_MISSING,
                f"expected generated parts absent from session census: {', '.join(missing)}",
            )
        return tuple(present), measurements, volumes

    def import_cad_file(self, path: Path, name: str = "") -> dict[str, Any]:
        """Import a STEP, STL, or 3MF file into the sidecar session."""
        controller = self._require_controller()
        absolute = Path(path)
        if not absolute.is_absolute():
            raise GenerationError(
                GenerationErrorCode.WORKSPACE_ESCAPE,
                "import paths must be resolved absolutes under the workspace",
            )
        text = controller.call_tool(
            "import_cad_file",
            {"path": str(absolute), "name": name},
            timeout_s=self._config.request_timeout_s,
        )
        return _embedded_json(text)

    def find_holes_part(self, name: str) -> dict[str, Any]:
        """Recognize holes and hole patterns on a named session part."""
        controller = self._require_controller()
        text = controller.call_tool(
            "find_holes",
            {"object_name": name},
            timeout_s=self._config.request_timeout_s,
        )
        return _embedded_json(text)

    def find_bosses_part(self, name: str) -> dict[str, Any]:
        """Recognize cylindrical bosses on a named session part."""
        controller = self._require_controller()
        text = controller.call_tool(
            "find_bosses",
            {"object_name": name},
            timeout_s=self._config.request_timeout_s,
        )
        return _embedded_json(text)

    def compare_parts(self, a: str, b: str, kind: str = "shape") -> dict[str, Any]:
        """Compare two named session shapes (shape/fit/align)."""
        controller = self._require_controller()
        text = controller.call_tool(
            "compare",
            {"a": a, "b": b, "kind": kind},
            timeout_s=self._config.request_timeout_s,
        )
        return _embedded_json(text)

    def _require_controller(self) -> SidecarProcessController:
        if self._controller is None:
            raise GenerationError(
                GenerationErrorCode.BACKEND_UNAVAILABLE, "generation backend is not started"
            )
        return self._controller
