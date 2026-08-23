"""Validate the bounded, sanitized 006G targeted-inspection evidence inventory."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import statistics
from pathlib import Path
from typing import Any

REPOSITORY = Path(__file__).resolve().parents[1]
DEFAULT_ROOT = REPOSITORY / "tests" / "evidence" / "targeted-object-inspection"
MANIFEST_NAME = "manifest.json"
REQUIRED_ARTIFACTS = (
    "environment",
    "public-discovery",
    "native-fixtures",
    "identity-lifecycle",
    "repeated-sequential",
    "bounded-concurrent",
    "byte-boundary",
    "public-mcp",
    "doctor",
    "non-mutation",
    "cleanup",
)
_LOCAL_PATH = re.compile(r"(?i)(?:[a-z]:\\|/users/|\\users\\)")
_MEMORY_ADDRESS = re.compile(r"0x[0-9a-fA-F]{6,}")
_REQUIRED_AFTER_DELETE = frozenset({"Body", "Box", "Group", "Pad", "Sketch", "Unsupported"})
_ORIGIN_FAMILY_NAME = re.compile(
    r"^(?:Origin|XY_Plane|XZ_Plane|YZ_Plane|X_Axis|Y_Axis|Z_Axis)\d{0,3}$"
)
_SECRET_KEY = re.compile(r"(?i)(token|credential|authorization|password|secret)")
_OPAQUE_IDS = {
    "document_id": re.compile(r"^doc_[A-Za-z0-9_-]{22}$"),
    "object_id": re.compile(r"^obj_[A-Za-z0-9_-]{22}$"),
    "identity_session_id": re.compile(r"^ids_[A-Za-z0-9_-]{22}$"),
    "document_ref": re.compile(r"^doc_[A-Za-z0-9_-]{22}$"),
    "object_ref": re.compile(r"^obj_[A-Za-z0-9_-]{22}$"),
    "identity_session_ref": re.compile(r"^ids_[A-Za-z0-9_-]{22}$"),
}
_SNAPSHOT_ID = re.compile(r"^snap_[A-Za-z0-9_-]{22}$")


def _property(
    property_id: str,
    label: str,
    group: str,
    value: dict[str, Any],
) -> dict[str, Any]:
    return {
        "property_id": property_id,
        "label": label,
        "group": group,
        "value": value,
        "source": "freecad_property",
        "confidence": "reported",
        "editable": False,
    }


_EXPECTED_NATIVE: dict[str, dict[str, Any]] = {
    "Box": {
        "label": "Fixture Box",
        "type_id": "Part::Box",
        "classification": "curated_properties",
        "groups": ["dimensions"],
        "properties": [
            _property(
                "height",
                "Height",
                "dimensions",
                {"kind": "quantity", "number": 30.0, "unit": "mm", "display": "30 mm"},
            ),
            _property(
                "length",
                "Length",
                "dimensions",
                {"kind": "quantity", "number": 10.0, "unit": "mm", "display": "10 mm"},
            ),
            _property(
                "width",
                "Width",
                "dimensions",
                {"kind": "quantity", "number": 20.0, "unit": "mm", "display": "20 mm"},
            ),
        ],
    },
    "Cylinder": {
        "label": "Fixture Cylinder",
        "type_id": "Part::Cylinder",
        "classification": "curated_properties",
        "groups": ["dimensions"],
        "properties": [
            _property(
                "angle",
                "Angle",
                "dimensions",
                {"kind": "quantity", "number": 270.0, "unit": "deg", "display": "270 deg"},
            ),
            _property(
                "height",
                "Height",
                "dimensions",
                {"kind": "quantity", "number": 25.0, "unit": "mm", "display": "25 mm"},
            ),
            _property(
                "radius",
                "Radius",
                "dimensions",
                {"kind": "quantity", "number": 5.0, "unit": "mm", "display": "5 mm"},
            ),
        ],
    },
    "Pad": {
        "label": "Pad",
        "type_id": "PartDesign::Pad",
        "classification": "curated_properties",
        "groups": ["dimensions", "state"],
        "properties": [
            _property(
                "length",
                "Length",
                "dimensions",
                {"kind": "quantity", "number": 12.0, "unit": "mm", "display": "12 mm"},
            ),
            _property("midplane", "Midplane", "state", {"kind": "boolean", "value": True}),
            _property("reversed", "Reversed", "state", {"kind": "boolean", "value": False}),
        ],
    },
    "Body": {
        "label": "Fixture Body",
        "type_id": "PartDesign::Body",
        "classification": "metadata_only",
        "groups": [],
        "properties": [],
    },
    "Sketch": {
        "label": "Sketch",
        "type_id": "Sketcher::SketchObject",
        "classification": "metadata_only",
        "groups": [],
        "properties": [],
    },
    "Group": {
        "label": "Fixture Group",
        "type_id": "App::DocumentObjectGroup",
        "classification": "metadata_only",
        "groups": [],
        "properties": [],
    },
}


class EvidenceValidationError(ValueError):
    """One or more release-evidence invariants are absent or unsafe."""


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":"))


def _canonical_bytes(value: Any, *, newline: bool = False) -> bytes:
    encoded = _canonical(value).encode("utf-8")
    return encoded + b"\n" if newline else encoded


def _expected_bridge_probe() -> dict[str, Any]:
    def payload(padding: int) -> dict[str, Any]:
        return {
            "protocol_version": "0.1",
            "request_id": "boundary",
            "ok": True,
            "result": {"padding": "x" * padding},
            "error": None,
        }

    base = len(_canonical_bytes(payload(0), newline=True))
    filler = 65_536 - base
    exact = _canonical_bytes(payload(filler), newline=True)
    adjacent = _canonical_bytes(payload(filler + 1), newline=True)
    fallback = _canonical_bytes(
        {
            "protocol_version": "0.1",
            "request_id": "boundary",
            "ok": False,
            "result": None,
            "error": {
                "code": "PAYLOAD_TOO_LARGE",
                "retryable": False,
                "message": "Bridge response payload exceeds the configured limit.",
            },
        },
        newline=True,
    )
    return {
        "filler_bytes": filler,
        "exact_input_bytes": len(exact),
        "exact_input_sha256": hashlib.sha256(exact).hexdigest(),
        "exact_output_bytes": len(exact),
        "exact_output_sha256": hashlib.sha256(exact).hexdigest(),
        "adjacent_input_bytes": len(adjacent),
        "adjacent_input_sha256": hashlib.sha256(adjacent).hexdigest(),
        "adjacent_output_bytes": len(fallback),
        "adjacent_error_code": "PAYLOAD_TOO_LARGE",
    }


def _expected_public_probe() -> dict[str, Any]:
    base = len(_canonical_bytes({"padding": ""}))
    filler = 65_536 - base
    exact = _canonical_bytes({"padding": "x" * filler})
    adjacent = _canonical_bytes({"padding": "x" * (filler + 1)})
    return {
        "filler_bytes": filler,
        "exact_bytes": len(exact),
        "exact_sha256": hashlib.sha256(exact).hexdigest(),
        "exact_within_limit": True,
        "adjacent_bytes": len(adjacent),
        "adjacent_sha256": hashlib.sha256(adjacent).hexdigest(),
        "adjacent_within_limit": False,
    }


def validate_evidence(root: Path = DEFAULT_ROOT, *, allow_pending: bool = False) -> None:
    manifest_path = root / MANIFEST_NAME
    manifest = _read_json(manifest_path)
    if set(manifest) != {"schema", "milestone", "artifacts"}:
        raise EvidenceValidationError("manifest fields are not exact")
    if manifest["schema"] != "cadforge.006g-evidence-manifest/0.1":
        raise EvidenceValidationError("manifest schema is invalid")
    if manifest["milestone"] != "006G":
        raise EvidenceValidationError("manifest milestone is invalid")
    artifacts = manifest["artifacts"]
    if not isinstance(artifacts, list) or len(artifacts) != len(REQUIRED_ARTIFACTS):
        raise EvidenceValidationError("manifest artifact inventory is incomplete")
    names: list[str] = []
    for entry in artifacts:
        if not isinstance(entry, dict) or set(entry) != {"name", "path", "status"}:
            raise EvidenceValidationError("artifact entry fields are not exact")
        name = entry["name"]
        path = entry["path"]
        status = entry["status"]
        if not isinstance(name, str) or not isinstance(path, str):
            raise EvidenceValidationError("artifact name and path must be strings")
        if path != f"{name}.json" or "/" in path or "\\" in path:
            raise EvidenceValidationError("artifact path is not canonical")
        if status not in {"pending", "passed"}:
            raise EvidenceValidationError("artifact status is invalid")
        names.append(name)
        if status == "pending":
            if not allow_pending:
                raise EvidenceValidationError(f"required evidence remains pending: {name}")
            continue
        payload = _read_json(root / path)
        _validate_artifact(name, payload)
        _scan_safe(payload, context=name)
    if tuple(names) != REQUIRED_ARTIFACTS or len(names) != len(set(names)):
        raise EvidenceValidationError("artifact inventory order or uniqueness is invalid")


def _validate_artifact(name: str, payload: dict[str, Any]) -> None:
    if payload.get("schema") != f"cadforge.006g-{name}/0.1" or payload.get("passed") is not True:
        raise EvidenceValidationError(f"artifact did not pass its exact schema: {name}")
    validators = {
        "environment": _validate_environment,
        "public-discovery": _validate_discovery,
        "native-fixtures": _validate_fixtures,
        "identity-lifecycle": _validate_identity,
        "repeated-sequential": _validate_repeated,
        "bounded-concurrent": _validate_concurrent,
        "byte-boundary": _validate_bytes,
        "public-mcp": _validate_public_mcp,
        "doctor": _validate_doctor,
        "non-mutation": _validate_non_mutation,
        "cleanup": _validate_cleanup,
    }
    validators[name](payload)


def _validate_environment(payload: dict[str, Any]) -> None:
    expected = {
        "cadforge": "0.8.0",
        "bridge": "0.1.0",
        "protocol": "0.1",
        "freecad": "1.1.1",
    }
    if payload.get("versions") != expected:
        raise EvidenceValidationError("runtime versions are not pinned")


def _validate_discovery(payload: dict[str, Any]) -> None:
    expected = [
        "cadforge_active_document",
        "cadforge_capabilities",
        "cadforge_dependencies",
        "cadforge_health",
        "cadforge_inspect_object",
        "cadforge_list_objects",
    ]
    if payload.get("tools") != expected:
        raise EvidenceValidationError("public tool inventory is not exact")
    if payload.get("targeted_capability") is not True:
        raise EvidenceValidationError("targeted bridge capability is absent")
    if payload.get("targeted_inspection_compatible") is not True:
        raise EvidenceValidationError("public targeted compatibility is false")
    if payload.get("availability") != {name: True for name in expected}:
        raise EvidenceValidationError("public tool availability is not exact")


def _validate_fixtures(payload: dict[str, Any]) -> None:
    required = {
        "Part::Box",
        "Part::Cylinder",
        "PartDesign::Body",
        "Sketcher::SketchObject",
        "PartDesign::Pad",
        "App::DocumentObjectGroup",
        "Part::Feature",
    }
    if set(payload.get("type_ids", [])) != required:
        raise EvidenceValidationError("native fixture matrix is incomplete")
    if payload.get("property_kinds") != ["boolean", "quantity"]:
        raise EvidenceValidationError("typed property families are incomplete")
    if payload.get("units") != ["deg", "mm"]:
        raise EvidenceValidationError("canonical units are incomplete")
    if payload.get("unsupported_type_code") != "OPERATION_UNAVAILABLE":
        raise EvidenceValidationError("unsupported native type did not fail closed")
    if payload.get("no_active_document") != "NO_ACTIVE_DOCUMENT":
        raise EvidenceValidationError("no-active-document fixture is unproven")
    if payload.get("empty_document") is not True:
        raise EvidenceValidationError("empty-document fixture is unproven")
    if payload.get("targeted_limit") != 16:
        raise EvidenceValidationError("targeted property limit is invalid")
    objects = payload.get("objects")
    if not isinstance(objects, dict) or set(objects) != set(_EXPECTED_NATIVE):
        raise EvidenceValidationError("native semantic matrix is incomplete")
    document_ids: set[str] = set()
    identity_session_ids: set[str] = set()
    object_ids: set[str] = set()
    snapshot_ids: set[str] = set()
    for name, expected in _EXPECTED_NATIVE.items():
        result = objects.get(name)
        if not isinstance(result, dict):
            raise EvidenceValidationError(f"native result is invalid: {name}")
        _validate_native_result(name, result, expected)
        document_ids.add(result["document_id"])
        identity_session_ids.add(result["identity_session_id"])
        object_ids.add(result["object_id"])
        snapshot_ids.add(result["snapshot_id"])
    if len(document_ids) != 1 or len(identity_session_ids) != 1:
        raise EvidenceValidationError("native document/session correlation is inconsistent")
    if len(object_ids) != len(_EXPECTED_NATIVE) or len(snapshot_ids) != len(_EXPECTED_NATIVE):
        raise EvidenceValidationError("native object/snapshot identity is not unique")
    if payload.get("unsupported_internal") != {
        "code": "FREECAD_INSPECTION_FAILED",
        "message_code": "unsupported_object_type",
    }:
        raise EvidenceValidationError("internal unsupported-type result is invalid")


def _validate_native_result(name: str, result: dict[str, Any], expected: dict[str, Any]) -> None:
    required_fields = {
        "schema_version",
        "document_id",
        "object_id",
        "snapshot_id",
        "identity_session_id",
        "internal_name",
        "label",
        "type_id",
        "capability",
        "properties",
        "omissions",
        "complete",
        "truncated",
        "ordering",
        "inspection_scope",
    }
    if set(result) != required_fields:
        raise EvidenceValidationError(f"native result fields are not exact: {name}")
    if result.get("schema_version") != "targeted-object-inspection/0.1":
        raise EvidenceValidationError(f"native result schema is invalid: {name}")
    if result.get("internal_name") != name or result.get("label") != expected["label"]:
        raise EvidenceValidationError(f"native metadata is invalid: {name}")
    if result.get("type_id") != expected["type_id"]:
        raise EvidenceValidationError(f"native TypeId is invalid: {name}")
    for key in ("document_id", "object_id", "identity_session_id"):
        value = result.get(key)
        if not isinstance(value, str) or not _OPAQUE_IDS[key].fullmatch(value):
            raise EvidenceValidationError(f"native opaque identity is invalid: {name}.{key}")
    snapshot_id = result.get("snapshot_id")
    if not isinstance(snapshot_id, str) or not _SNAPSHOT_ID.fullmatch(snapshot_id):
        raise EvidenceValidationError(f"native snapshot identity is invalid: {name}")
    capability = {
        "classification": expected["classification"],
        "cost": "low",
        "supported_groups": expected["groups"],
        "property_count": len(expected["properties"]),
        "write_enabled": False,
    }
    if result.get("capability") != capability:
        raise EvidenceValidationError(f"native capability is invalid: {name}")
    if result.get("properties") != expected["properties"]:
        raise EvidenceValidationError(f"native properties are invalid: {name}")
    if result.get("omissions") != []:
        raise EvidenceValidationError(f"native omissions are invalid: {name}")
    if (
        result.get("complete") is not True
        or result.get("truncated") is not False
        or result.get("ordering") != "property_id_ascending"
        or result.get("inspection_scope") != "curated_type_registry"
    ):
        raise EvidenceValidationError(f"native completeness/ordering is invalid: {name}")


def _validate_identity(payload: dict[str, Any]) -> None:
    label = payload.get("label_observation")
    lifecycle = payload.get("delete_recreate_observation")
    restart = payload.get("restart_observation")
    if not all(isinstance(value, dict) for value in (label, lifecycle, restart)):
        raise EvidenceValidationError("identity lifecycle observations are incomplete")

    assert isinstance(label, dict)
    assert isinstance(lifecycle, dict)
    assert isinstance(restart, dict)
    if set(label) != {"internal_name", "original_object_id", "listed_object_id"}:
        raise EvidenceValidationError("Label identity observation fields are invalid")
    if label["internal_name"] != "Box":
        raise EvidenceValidationError("Label identity target is invalid")
    _require_object_id(label["original_object_id"], "Label original")
    _require_object_id(label["listed_object_id"], "Label listed")
    label_preserved = label["original_object_id"] == label["listed_object_id"]

    expected_lifecycle_fields = {
        "original_object_id",
        "delete_action",
        "post_delete_internal_names",
        "old_id_inspection",
        "recreate_action",
        "recreated_internal_name",
        "recreated_type_id",
        "recreated_object_id",
    }
    if set(lifecycle) != expected_lifecycle_fields:
        raise EvidenceValidationError("delete/recreate observation fields are invalid")
    old_object_id = lifecycle["original_object_id"]
    recreated_object_id = lifecycle["recreated_object_id"]
    _require_object_id(old_object_id, "delete original")
    _require_object_id(recreated_object_id, "recreated")
    _validate_action(lifecycle["delete_action"], 5, "delete", "deleted", True)
    _validate_action(lifecycle["recreate_action"], 6, "recreate", "type_id", "Part::Cylinder")
    post_delete_names = lifecycle["post_delete_internal_names"]
    if (
        not isinstance(post_delete_names, list)
        or any(not isinstance(name, str) for name in post_delete_names)
        or len(post_delete_names) != len(set(post_delete_names))
        or not _REQUIRED_AFTER_DELETE.issubset(set(post_delete_names))
        or any(
            name not in _REQUIRED_AFTER_DELETE and _ORIGIN_FAMILY_NAME.fullmatch(name) is None
            for name in post_delete_names
        )
    ):
        raise EvidenceValidationError("post-delete membership is invalid")
    _validate_stale_observation(
        lifecycle["old_id_inspection"],
        old_object_id,
        "runtime-stale",
        "post-delete",
    )
    if (
        lifecycle["recreated_internal_name"] != "Cylinder"
        or lifecycle["recreated_type_id"] != "Part::Cylinder"
    ):
        raise EvidenceValidationError("recreated Cylinder metadata is invalid")
    rotated_object = old_object_id != recreated_object_id

    if set(restart) != {
        "action",
        "pre_restart_session_id",
        "post_restart_session_id",
        "pre_restart_object_id",
        "old_id_inspection",
    }:
        raise EvidenceValidationError("restart observation fields are invalid")
    _validate_action(restart["action"], 7, "restart")
    pre_session = restart["pre_restart_session_id"]
    post_session = restart["post_restart_session_id"]
    if not all(
        isinstance(value, str) and _OPAQUE_IDS["identity_session_id"].fullmatch(value)
        for value in (pre_session, post_session)
    ):
        raise EvidenceValidationError("restart identity sessions are invalid")
    pre_restart_object_id = restart["pre_restart_object_id"]
    _require_object_id(pre_restart_object_id, "pre-restart")
    _validate_stale_observation(
        restart["old_id_inspection"],
        pre_restart_object_id,
        "runtime-restart-stale",
        "post-restart",
    )
    rotated_session = pre_session != post_session

    derived = {
        "label_preserved_id": label_preserved,
        "deleted_absent_before_recreate": "Cylinder" not in post_delete_names,
        "delete_recreate_rotated_id": rotated_object,
        "old_id_stale": True,
        "restart_rotated_session": rotated_session,
        "pre_restart_id_stale": True,
    }
    if not all(value is True for value in derived.values()):
        raise EvidenceValidationError("identity lifecycle proof is incomplete")
    if any(payload.get(key) is not value for key, value in derived.items()):
        raise EvidenceValidationError("identity lifecycle summary is not derived")


def _require_object_id(value: Any, prefix: str) -> None:
    if not isinstance(value, str) or not _OPAQUE_IDS["object_id"].fullmatch(value):
        raise EvidenceValidationError(f"{prefix} object identity is invalid")


def _validate_action(
    payload: Any,
    sequence: int,
    action: str,
    result_key: str | None = None,
    result_value: Any = None,
) -> None:
    expected = {"sequence", "action", "passed"}
    if result_key is not None:
        expected.add(result_key)
    if not isinstance(payload, dict) or set(payload) != expected:
        raise EvidenceValidationError(f"{action} action acknowledgement is invalid")
    if (
        payload["sequence"] != sequence
        or payload["action"] != action
        or payload["passed"] is not True
        or (result_key is not None and payload[result_key] != result_value)
    ):
        raise EvidenceValidationError(f"{action} action acknowledgement is invalid")


def _validate_stale_observation(
    payload: Any,
    object_id: str,
    request_id: str,
    prefix: str,
) -> None:
    if not isinstance(payload, dict) or set(payload) != {
        "requested_object_id",
        "requested_request_id",
        "response_request_id",
        "value_present",
        "error",
    }:
        raise EvidenceValidationError(f"{prefix} stale observation fields are invalid")
    if (
        payload["requested_object_id"] != object_id
        or payload["requested_request_id"] != request_id
        or payload["response_request_id"] != request_id
        or payload["value_present"] is not False
        or payload["error"]
        != {
            "schema_version": "inspection-error/0.1",
            "code": "STALE_OBJECT_ID",
            "retryable": False,
            "message_code": "stale_object_id",
        }
    ):
        raise EvidenceValidationError(f"{prefix} stale correlation/error contract is invalid")


def _validate_repeated(payload: dict[str, Any]) -> None:
    if payload.get("count") != 100:
        raise EvidenceValidationError("sequential inspection count is invalid")
    _validate_observations(payload, "sequential", 100)


def _validate_concurrent(payload: dict[str, Any]) -> None:
    if payload.get("count") != 12 or payload.get("deadline_seconds") != 2.0:
        raise EvidenceValidationError("concurrent inspection count is invalid")
    _validate_observations(payload, "concurrent", 12, deadline_seconds=2.0)


def _validate_observations(
    payload: dict[str, Any],
    prefix: str,
    count: int,
    *,
    deadline_seconds: float | None = None,
) -> None:
    requested_object_id = payload.get("requested_object_id")
    if not isinstance(requested_object_id, str) or not requested_object_id.startswith("obj_"):
        raise EvidenceValidationError(f"{prefix} requested object identity is invalid")
    observations = payload.get("observations")
    if not isinstance(observations, list) or len(observations) != count:
        raise EvidenceValidationError(f"{prefix} observations are incomplete")
    expected_ids = [
        f"{prefix}-{index:03d}" if prefix == "sequential" else f"{prefix}-{index:02d}"
        for index in range(count)
    ]
    snapshots: list[str] = []
    elapsed: list[float] = []
    expected_fields = {
        "requested_request_id",
        "response_request_id",
        "object_id",
        "snapshot_id",
    }
    expected_fields.add("latency_ms")
    for expected_request_id, observation in zip(expected_ids, observations, strict=True):
        if not isinstance(observation, dict) or set(observation) != expected_fields:
            raise EvidenceValidationError(f"{prefix} observation fields are invalid")
        if observation["requested_request_id"] != expected_request_id:
            raise EvidenceValidationError(f"{prefix} request sequence is invalid")
        if observation["response_request_id"] != expected_request_id:
            raise EvidenceValidationError(f"{prefix} response correlation is invalid")
        if observation["object_id"] != requested_object_id:
            raise EvidenceValidationError(f"{prefix} object identity changed")
        snapshot_id = observation["snapshot_id"]
        if not isinstance(snapshot_id, str) or not _SNAPSHOT_ID.fullmatch(snapshot_id):
            raise EvidenceValidationError(f"{prefix} snapshot identity is invalid")
        snapshots.append(snapshot_id)
        latency = observation["latency_ms"]
        if type(latency) not in {int, float} or latency < 0:
            raise EvidenceValidationError(f"{prefix} observation latency is invalid")
        elapsed.append(float(latency))
    if len(set(snapshots)) != count:
        raise EvidenceValidationError(f"{prefix} snapshot identities are not fresh")
    _validate_latencies(payload, observed=elapsed)
    if deadline_seconds is not None:
        deadline_ms = deadline_seconds * 1000
        if any(value > deadline_ms for value in elapsed):
            raise EvidenceValidationError("concurrent completion exceeded the deadline")


def _validate_latencies(payload: dict[str, Any], *, observed: list[float]) -> None:
    values = payload.get("latency_ms")
    if not isinstance(values, dict) or set(values) != {"min", "median", "max"}:
        raise EvidenceValidationError("latency summary is incomplete")
    if any(type(value) not in {int, float} or value < 0 for value in values.values()):
        raise EvidenceValidationError("latency summary is invalid")
    expected = {
        "min": round(min(observed), 3),
        "median": round(statistics.median(observed), 3),
        "max": round(max(observed), 3),
    }
    if values != expected:
        raise EvidenceValidationError("latency summary does not match observations")


def _validate_bytes(payload: dict[str, Any]) -> None:
    if payload.get("ceiling") != 65_536:
        raise EvidenceValidationError("byte ceiling is invalid")
    targeted_bridge_max = payload.get("targeted_bridge_observed_max")
    targeted_public_max = payload.get("targeted_public_observed_max")
    if type(targeted_bridge_max) is not int or not 0 < targeted_bridge_max < 65_536:
        raise EvidenceValidationError("observed targeted bridge size is invalid")
    if type(targeted_public_max) is not int or not 0 < targeted_public_max < 65_536:
        raise EvidenceValidationError("observed targeted public size is invalid")
    expected_bridge = _expected_bridge_probe()
    bridge_probe = payload.get("bridge_probe")
    if bridge_probe != expected_bridge:
        raise EvidenceValidationError("bridge boundary observations are invalid")
    expected_public = _expected_public_probe()
    if payload.get("public_probe") != expected_public:
        raise EvidenceValidationError("public boundary observations are invalid")


def _validate_public_mcp(payload: dict[str, Any]) -> None:
    if payload.get("valid_error") is not False:
        raise EvidenceValidationError("real public inspection call failed")
    valid = payload.get("valid")
    if not isinstance(valid, dict) or valid.get("schema") != "cadforge.tool-result/0.8":
        raise EvidenceValidationError("public inspection result schema is invalid")
    result_fields = {
        "schema",
        "request_id",
        "generated_at",
        "ok",
        "error",
        "warnings",
        "truncated",
        "next_cursor",
        "tool",
        "data",
    }
    if set(valid) != result_fields:
        raise EvidenceValidationError("public inspection result fields are not exact")
    if (
        valid.get("ok") is not True
        or valid.get("error") is not None
        or valid.get("tool") != "cadforge_inspect_object"
        or valid.get("warnings") != []
        or valid.get("truncated") is not False
        or valid.get("next_cursor") is not None
        or not isinstance(valid.get("generated_at"), str)
    ):
        raise EvidenceValidationError("public inspection success envelope is invalid")
    data = valid.get("data")
    if not isinstance(data, dict):
        raise EvidenceValidationError("public inspection data is absent")
    requested_object_ref = payload.get("requested_object_ref")
    if not isinstance(requested_object_ref, str):
        raise EvidenceValidationError("public requested object reference is absent")
    _validate_public_box(data, requested_object_ref)
    unsupported = payload.get("unsupported")
    if payload.get("unsupported_error") is not True or not isinstance(unsupported, dict):
        raise EvidenceValidationError("public unsupported result is invalid")
    if set(unsupported) != result_fields:
        raise EvidenceValidationError("public unsupported result fields are not exact")
    error = unsupported.get("error")
    if (
        unsupported.get("schema") != "cadforge.tool-result/0.8"
        or unsupported.get("ok") is not False
        or unsupported.get("data") is not None
        or unsupported.get("tool") != "cadforge_inspect_object"
        or unsupported.get("warnings") != []
        or unsupported.get("truncated") is not False
        or unsupported.get("next_cursor") is not None
        or not isinstance(unsupported.get("generated_at"), str)
        or not isinstance(error, dict)
        or error.get("schema") != "cadforge.error/0.8"
        or error.get("code") != "OPERATION_UNAVAILABLE"
        or error.get("request_id") != unsupported.get("request_id")
        or error.get("details") != []
    ):
        raise EvidenceValidationError("public unsupported contract is invalid")
    valid_request = valid.get("request_id")
    unsupported_request = unsupported.get("request_id")
    if (
        not isinstance(valid_request, str)
        or not valid_request
        or not isinstance(unsupported_request, str)
        or not unsupported_request
        or valid_request == unsupported_request
    ):
        raise EvidenceValidationError("public request correlation is invalid")


def _validate_public_box(data: dict[str, Any], requested_object_ref: str) -> None:
    expected = _EXPECTED_NATIVE["Box"]
    required_data_fields = {
        "document_ref",
        "identity_session_ref",
        "inspection_scope",
        "internal_name",
        "label",
        "object_ref",
        "snapshot_ref",
        "type_id",
        "capability",
        "properties",
        "omissions",
        "complete",
        "truncated",
        "ordering",
    }
    if not isinstance(data, dict) or set(data) != required_data_fields:
        raise EvidenceValidationError("public Box data fields are not exact")
    if data.get("object_ref") != requested_object_ref:
        raise EvidenceValidationError("public object reference correlation is invalid")
    for field in ("document_ref", "object_ref", "identity_session_ref"):
        value = data.get(field)
        if not isinstance(value, str) or not _OPAQUE_IDS[field].fullmatch(value):
            raise EvidenceValidationError(f"public identity is invalid: {field}")
    snapshot = data.get("snapshot_ref")
    if not isinstance(snapshot, str) or not _SNAPSHOT_ID.fullmatch(snapshot):
        raise EvidenceValidationError("public snapshot is invalid")
    if (
        data.get("internal_name") != "Box"
        or data.get("label") != expected["label"]
        or data.get("type_id") != expected["type_id"]
    ):
        raise EvidenceValidationError("public Box metadata is invalid")
    expected_capability = {
        "classification": "curated_properties",
        "cost": "low",
        "supported_groups": ["dimensions"],
        "property_count": 3,
        "write_enabled": False,
    }
    if data.get("capability") != expected_capability:
        raise EvidenceValidationError("public Box capability is invalid")
    if data.get("properties") != expected["properties"]:
        raise EvidenceValidationError("public Box properties are invalid")
    if (
        data.get("omissions") != []
        or data.get("complete") is not True
        or data.get("truncated") is not False
        or data.get("ordering") != "property_id_ascending"
        or data.get("inspection_scope") != "curated_type_registry"
    ):
        raise EvidenceValidationError("public Box completeness/ordering is invalid")


def _validate_doctor(payload: dict[str, Any]) -> None:
    if payload.get("check_count") != 19:
        raise EvidenceValidationError("doctor check count changed")
    if payload.get("schema_version") != "cadforge.doctor/0.8.0":
        raise EvidenceValidationError("doctor schema is invalid")
    alignment = payload.get("alignment")
    if alignment not in {"healthy", "warning"}:
        raise EvidenceValidationError("installed runtime is not fully aligned")
    development = payload.get("development_provenance")
    if development is not (alignment == "warning"):
        raise EvidenceValidationError("doctor development provenance is inconsistent")
    if payload.get("targeted_capability") is not True:
        raise EvidenceValidationError("doctor did not observe the targeted capability")


def _validate_non_mutation(payload: dict[str, Any]) -> None:
    if payload.get("observed_equal") is not True:
        raise EvidenceValidationError("observable CAD state changed during read-only calls")
    required = {
        "active_document",
        "document_identity",
        "object_count_order",
        "object_metadata",
        "inspected_scalars",
        "dependency_fingerprint",
        "modified_state",
        "selection",
        "visibility",
        "active_workbench",
    }
    if set(payload.get("compared", [])) != required:
        raise EvidenceValidationError("non-mutation comparison is incomplete")


def _validate_cleanup(payload: dict[str, Any]) -> None:
    required_false = (
        "listener_after",
        "freecad_running_after",
        "controller_running_after",
        "temporary_profile_present_after",
        "token_persisted",
    )
    if not all(payload.get(key) is False for key in required_false):
        raise EvidenceValidationError("runtime cleanup is incomplete")
    if payload.get("installed_parity") is not True:
        raise EvidenceValidationError("installed add-on parity is unproven")


def _scan_safe(value: Any, *, context: str) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            safe_secret_marker = item is False or item is None or item == "redacted"
            if _SECRET_KEY.search(str(key)) and not safe_secret_marker:
                raise EvidenceValidationError(f"secret-bearing evidence field: {context}.{key}")
            _scan_safe(item, context=f"{context}.{key}")
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _scan_safe(item, context=f"{context}[{index}]")
        return
    if not isinstance(value, str):
        return
    if _LOCAL_PATH.search(value) or _MEMORY_ADDRESS.search(value) or "Traceback" in value:
        raise EvidenceValidationError(f"unsafe evidence text: {context}")


def _read_json(path: Path) -> dict[str, Any]:
    try:
        if not path.is_file() or path.is_symlink() or path.stat().st_size > 262_144:
            raise EvidenceValidationError(f"evidence file is unavailable or oversized: {path.name}")
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise EvidenceValidationError(f"evidence JSON is invalid: {path.name}") from exc
    if not isinstance(payload, dict):
        raise EvidenceValidationError(f"evidence root must be an object: {path.name}")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--allow-pending", action="store_true")
    arguments = parser.parse_args()
    validate_evidence(arguments.root, allow_pending=arguments.allow_pending)
    print("targeted object inspection evidence: PASS")


if __name__ == "__main__":
    main()
