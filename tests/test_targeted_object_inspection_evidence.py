from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest


def _validator() -> Any:
    path = Path("scripts/validate_targeted_object_inspection_evidence.py")
    spec = importlib.util.spec_from_file_location("targeted_evidence_validator", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _capture_module() -> Any:
    path = Path("scripts/capture_006g_targeted_inspection.py")
    spec = importlib.util.spec_from_file_location("targeted_evidence_capture", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _native_objects() -> dict[str, Any]:
    objects: dict[str, Any] = {}
    for index, (name, expected) in enumerate(_validator()._EXPECTED_NATIVE.items()):
        object_token = chr(ord("A") + index) * 22
        snapshot_token = f"{index:022d}"
        properties = json.loads(json.dumps(expected["properties"]))
        objects[name] = {
            "schema_version": "targeted-object-inspection/0.1",
            "document_id": "doc_DDDDDDDDDDDDDDDDDDDDDD",
            "object_id": f"obj_{object_token}",
            "snapshot_id": f"snap_{snapshot_token}",
            "identity_session_id": "ids_SSSSSSSSSSSSSSSSSSSSSS",
            "internal_name": name,
            "label": expected["label"],
            "type_id": expected["type_id"],
            "capability": {
                "classification": expected["classification"],
                "cost": "low",
                "supported_groups": expected["groups"],
                "property_count": len(properties),
                "write_enabled": False,
            },
            "properties": properties,
            "omissions": [],
            "complete": True,
            "truncated": False,
            "ordering": "property_id_ascending",
            "inspection_scope": "curated_type_registry",
        }
    return objects


def _public_box() -> dict[str, Any]:
    box = _native_objects()["Box"]
    assert isinstance(box, dict)
    return {
        "document_ref": box["document_id"],
        "object_ref": box["object_id"],
        "snapshot_ref": box["snapshot_id"],
        "identity_session_ref": box["identity_session_id"],
        "internal_name": box["internal_name"],
        "label": box["label"],
        "type_id": box["type_id"],
        "capability": box["capability"],
        "properties": box["properties"],
        "omissions": [],
        "complete": True,
        "truncated": False,
        "ordering": "property_id_ascending",
        "inspection_scope": "curated_type_registry",
    }


def _observations(prefix: str, count: int) -> list[dict[str, Any]]:
    width = 3 if prefix == "sequential" else 2
    return [
        {
            "requested_request_id": f"{prefix}-{index:0{width}d}",
            "response_request_id": f"{prefix}-{index:0{width}d}",
            "object_id": "obj_AAAAAAAAAAAAAAAAAAAAAA",
            "snapshot_id": f"snap_{index + 100:022d}",
            "latency_ms": 1.0,
        }
        for index in range(count)
    ]


def _set_slow_observation(value: dict[str, Any]) -> None:
    value["observations"][0]["latency_ms"] = 2001.0
    value["latency_ms"]["max"] = 2001.0


def _payload(name: str) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "schema": f"cadforge.006g-{name}/0.1",
        "passed": True,
    }
    payload.update(
        {
            "environment": {
                "versions": {
                    "cadforge": "0.8.0",
                    "bridge": "0.1.0",
                    "protocol": "0.1",
                    "freecad": "1.1.1",
                }
            },
            "public-discovery": {
                "tools": [
                    "cadforge_active_document",
                    "cadforge_capabilities",
                    "cadforge_dependencies",
                    "cadforge_health",
                    "cadforge_inspect_object",
                    "cadforge_list_objects",
                ],
                "targeted_capability": True,
                "targeted_inspection_compatible": True,
                "availability": {
                    "cadforge_active_document": True,
                    "cadforge_capabilities": True,
                    "cadforge_dependencies": True,
                    "cadforge_health": True,
                    "cadforge_inspect_object": True,
                    "cadforge_list_objects": True,
                },
            },
            "native-fixtures": {
                "type_ids": [
                    "Part::Box",
                    "Part::Cylinder",
                    "PartDesign::Body",
                    "Sketcher::SketchObject",
                    "PartDesign::Pad",
                    "App::DocumentObjectGroup",
                    "Part::Feature",
                ],
                "property_kinds": ["boolean", "quantity"],
                "units": ["deg", "mm"],
                "unsupported_type_code": "OPERATION_UNAVAILABLE",
                "no_active_document": "NO_ACTIVE_DOCUMENT",
                "empty_document": True,
                "targeted_limit": 16,
                "objects": _native_objects(),
                "unsupported_internal": {
                    "code": "FREECAD_INSPECTION_FAILED",
                    "message_code": "unsupported_object_type",
                },
            },
            "identity-lifecycle": {
                "label_observation": {
                    "internal_name": "Box",
                    "original_object_id": "obj_AAAAAAAAAAAAAAAAAAAAAA",
                    "listed_object_id": "obj_AAAAAAAAAAAAAAAAAAAAAA",
                },
                "delete_recreate_observation": {
                    "original_object_id": "obj_BBBBBBBBBBBBBBBBBBBBBB",
                    "delete_action": {
                        "sequence": 5,
                        "action": "delete",
                        "passed": True,
                        "deleted": True,
                    },
                    "post_delete_internal_names": [
                        "Body",
                        "Box",
                        "Group",
                        "Origin",
                        "Origin001",
                        "Pad",
                        "Sketch",
                        "Unsupported",
                        "XY_Plane",
                        "XZ_Plane",
                        "X_Axis",
                        "YZ_Plane",
                        "Y_Axis",
                        "Z_Axis",
                    ],
                    "old_id_inspection": {
                        "requested_object_id": "obj_BBBBBBBBBBBBBBBBBBBBBB",
                        "requested_request_id": "runtime-stale",
                        "response_request_id": "runtime-stale",
                        "value_present": False,
                        "error": {
                            "schema_version": "inspection-error/0.1",
                            "code": "STALE_OBJECT_ID",
                            "retryable": False,
                            "message_code": "stale_object_id",
                        },
                    },
                    "recreate_action": {
                        "sequence": 6,
                        "action": "recreate",
                        "passed": True,
                        "type_id": "Part::Cylinder",
                    },
                    "recreated_internal_name": "Cylinder",
                    "recreated_type_id": "Part::Cylinder",
                    "recreated_object_id": "obj_CCCCCCCCCCCCCCCCCCCCCC",
                },
                "restart_observation": {
                    "action": {"sequence": 7, "action": "restart", "passed": True},
                    "pre_restart_session_id": "ids_SSSSSSSSSSSSSSSSSSSSSS",
                    "post_restart_session_id": "ids_TTTTTTTTTTTTTTTTTTTTTT",
                    "pre_restart_object_id": "obj_AAAAAAAAAAAAAAAAAAAAAA",
                    "old_id_inspection": {
                        "requested_object_id": "obj_AAAAAAAAAAAAAAAAAAAAAA",
                        "requested_request_id": "runtime-restart-stale",
                        "response_request_id": "runtime-restart-stale",
                        "value_present": False,
                        "error": {
                            "schema_version": "inspection-error/0.1",
                            "code": "STALE_OBJECT_ID",
                            "retryable": False,
                            "message_code": "stale_object_id",
                        },
                    },
                },
                "label_preserved_id": True,
                "deleted_absent_before_recreate": True,
                "delete_recreate_rotated_id": True,
                "old_id_stale": True,
                "restart_rotated_session": True,
                "pre_restart_id_stale": True,
            },
            "repeated-sequential": {
                "count": 100,
                "requested_object_id": "obj_AAAAAAAAAAAAAAAAAAAAAA",
                "observations": _observations("sequential", 100),
                "latency_ms": {"min": 1.0, "median": 1.0, "max": 1.0},
            },
            "bounded-concurrent": {
                "count": 12,
                "requested_object_id": "obj_AAAAAAAAAAAAAAAAAAAAAA",
                "deadline_seconds": 2.0,
                "observations": _observations("concurrent", 12),
                "latency_ms": {"min": 1.0, "median": 1.0, "max": 1.0},
            },
            "byte-boundary": {
                "ceiling": 65_536,
                "targeted_bridge_observed_max": 2048,
                "targeted_public_observed_max": 2048,
                "bridge_probe": _validator()._expected_bridge_probe(),
                "public_probe": _validator()._expected_public_probe(),
            },
            "public-mcp": {
                "requested_object_ref": "obj_AAAAAAAAAAAAAAAAAAAAAA",
                "valid_error": False,
                "valid": {
                    "schema": "cadforge.tool-result/0.8",
                    "request_id": "public-valid",
                    "generated_at": "2026-08-15T00:00:00Z",
                    "ok": True,
                    "error": None,
                    "warnings": [],
                    "truncated": False,
                    "next_cursor": None,
                    "tool": "cadforge_inspect_object",
                    "data": _public_box(),
                },
                "unsupported_error": True,
                "unsupported": {
                    "schema": "cadforge.tool-result/0.8",
                    "request_id": "public-unsupported",
                    "generated_at": "2026-08-15T00:00:01Z",
                    "ok": False,
                    "error": {
                        "schema": "cadforge.error/0.8",
                        "code": "OPERATION_UNAVAILABLE",
                        "message": "Unavailable.",
                        "recovery": "Use a supported object.",
                        "retryable": False,
                        "request_id": "public-unsupported",
                        "details": [],
                    },
                    "warnings": [],
                    "truncated": False,
                    "next_cursor": None,
                    "tool": "cadforge_inspect_object",
                    "data": None,
                },
            },
            "doctor": {
                "check_count": 19,
                "schema_version": "cadforge.doctor/0.8.0",
                "alignment": "healthy",
                "development_provenance": False,
                "targeted_capability": True,
            },
            "non-mutation": {
                "observed_equal": True,
                "compared": [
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
                ],
            },
            "cleanup": {
                "listener_after": False,
                "freecad_running_after": False,
                "controller_running_after": False,
                "temporary_profile_present_after": False,
                "token_persisted": False,
                "installed_parity": True,
            },
        }[name]
    )
    return payload


def _write_inventory(root: Path, *, pending: bool = False) -> None:
    root.mkdir()
    artifacts = []
    for name in _validator().REQUIRED_ARTIFACTS:
        status = "pending" if pending else "passed"
        artifacts.append({"name": name, "path": f"{name}.json", "status": status})
        if not pending:
            (root / f"{name}.json").write_text(
                json.dumps(_payload(name)),
                encoding="utf-8",
            )
    (root / "manifest.json").write_text(
        json.dumps(
            {
                "schema": "cadforge.006g-evidence-manifest/0.1",
                "milestone": "006G",
                "artifacts": artifacts,
            }
        ),
        encoding="utf-8",
    )


def test_complete_pending_inventory_passes_only_pending_mode(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    _write_inventory(root, pending=True)

    validator = _validator()
    validator.validate_evidence(root, allow_pending=True)
    with pytest.raises(validator.EvidenceValidationError, match="remains pending"):
        validator.validate_evidence(root)


def test_strict_complete_inventory_passes(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    _write_inventory(root)
    _validator().validate_evidence(root)


def test_validator_treats_json_object_key_order_as_semantically_irrelevant(
    tmp_path: Path,
) -> None:
    root = tmp_path / "evidence"
    _write_inventory(root)
    payload = _payload("native-fixtures")
    box = payload["objects"]["Box"]
    box["capability"] = dict(reversed(list(box["capability"].items())))
    box["properties"][0] = dict(reversed(list(box["properties"][0].items())))
    (root / "native-fixtures.json").write_text(json.dumps(payload), encoding="utf-8")
    payload = _payload("public-mcp")
    valid_data = payload["valid"]["data"]
    valid_data["capability"] = dict(reversed(list(valid_data["capability"].items())))
    valid_data["properties"][0] = dict(reversed(list(valid_data["properties"][0].items())))
    (root / "public-mcp.json").write_text(json.dumps(payload), encoding="utf-8")

    _validator().validate_evidence(root)


def test_validator_rejects_unexpected_public_box_field(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    _write_inventory(root)
    payload = _payload("public-mcp")
    payload["valid"]["data"]["raw_repr"] = "leaked"
    (root / "public-mcp.json").write_text(json.dumps(payload), encoding="utf-8")
    validator = _validator()

    with pytest.raises(
        validator.EvidenceValidationError,
        match="public Box data fields are not exact",
    ):
        validator.validate_evidence(root)


def test_validator_accepts_real_freecad_body_origin_membership(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    _write_inventory(root)
    real_names = [
        "Body",
        "Box",
        "Group",
        "Origin",
        "Origin001",
        "Pad",
        "Sketch",
        "Unsupported",
        "XY_Plane",
        "XZ_Plane",
        "X_Axis",
        "YZ_Plane",
        "Y_Axis",
        "Z_Axis",
    ]
    assert set(real_names) - {"Cylinder"} == set(real_names)
    payload = _payload("identity-lifecycle")
    payload["delete_recreate_observation"]["post_delete_internal_names"] = real_names
    (root / "identity-lifecycle.json").write_text(json.dumps(payload), encoding="utf-8")

    _validator().validate_evidence(root)


@pytest.mark.parametrize(
    ("names", "match"),
    [
        (
            ["Body", "Box", "Group", "Pad", "Sketch", "Sneaky"],
            "post-delete membership",
        ),
        (
            [
                "Body",
                "Box",
                "Cylinder",
                "Group",
                "Pad",
                "Sketch",
                "Unsupported",
            ],
            "post-delete membership",
        ),
        (
            [
                "Body",
                "Box",
                "Box",
                "Group",
                "Pad",
                "Sketch",
                "Unsupported",
            ],
            "post-delete membership",
        ),
        (
            [
                "Body",
                "Box",
                "Group",
                "Pad",
                "Sketch",
                "Unsupported",
                "XY_Plane0099",
            ],
            "post-delete membership",
        ),
    ],
)
def test_validator_rejects_invalid_post_delete_membership(
    tmp_path: Path,
    names: list[str],
    match: str,
) -> None:
    root = tmp_path / "evidence"
    _write_inventory(root)
    payload = _payload("identity-lifecycle")
    payload["delete_recreate_observation"]["post_delete_internal_names"] = names
    (root / "identity-lifecycle.json").write_text(json.dumps(payload), encoding="utf-8")
    validator = _validator()

    with pytest.raises(validator.EvidenceValidationError, match=match):
        validator.validate_evidence(root)


def test_capture_probes_production_bridge_and_public_exact_boundaries() -> None:
    capture = _capture_module()
    validator = _validator()

    assert capture._bridge_boundary_probe() == validator._expected_bridge_probe()
    assert capture._public_boundary_probe() == validator._expected_public_probe()


def test_capture_summarizes_exact_persisted_rounded_latencies() -> None:
    capture = _capture_module()
    raw = [1.00049] * 50 + [1.00149] * 50
    observations = [{"latency_ms": round(value, 3)} for value in raw]

    summary = capture._observation_latency_summary(observations)

    assert summary == {"min": 1.0, "median": 1.0, "max": 1.001}
    assert capture._latencies(raw)["median"] == 1.001


def test_capture_does_not_recreate_until_exact_stale_rejection_is_proved(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    capture = _capture_module()
    actions: list[tuple[int, str]] = []

    def action(_root: Path, sequence: int, name: str) -> dict[str, Any]:
        actions.append((sequence, name))
        return {"sequence": sequence, "action": name, "passed": True, "deleted": True}

    stale_error = SimpleNamespace(
        code=capture.InspectionErrorCode.OBJECT_NOT_FOUND,
        retryable=False,
        message_code="object_not_found",
        model_dump=lambda mode=None: {},
    )
    client = SimpleNamespace(
        inspect_object=lambda **_kwargs: SimpleNamespace(
            request_id="runtime-stale", value=None, error=stale_error
        ),
        list_objects=lambda **_kwargs: pytest.fail("listing must not run after wrong stale error"),
    )
    monkeypatch.setattr(capture, "_action", action)

    with pytest.raises(RuntimeError, match="exact stale-object contract"):
        capture._capture_delete_recreate_lifecycle(
            Path("unused"), client, "obj_BBBBBBBBBBBBBBBBBBBBBB"
        )

    assert actions == [(5, "delete")]


def test_capture_does_not_recreate_until_post_delete_absence_is_proved(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    capture = _capture_module()
    actions: list[tuple[int, str]] = []

    def action(_root: Path, sequence: int, name: str) -> dict[str, Any]:
        actions.append((sequence, name))
        return {"sequence": sequence, "action": name, "passed": True, "deleted": True}

    stale_error = SimpleNamespace(
        code=capture.InspectionErrorCode.STALE_OBJECT_ID,
        retryable=False,
        message_code="stale_object_id",
        model_dump=lambda mode=None: {
            "schema_version": "inspection-error/0.1",
            "code": "STALE_OBJECT_ID",
            "retryable": False,
            "message_code": "stale_object_id",
        },
    )
    cylinder = SimpleNamespace(internal_name="Cylinder")
    client = SimpleNamespace(
        inspect_object=lambda **_kwargs: SimpleNamespace(
            request_id="runtime-stale", value=None, error=stale_error
        ),
        list_objects=lambda **_kwargs: SimpleNamespace(
            value=SimpleNamespace(objects=[cylinder]), error=None
        ),
    )
    monkeypatch.setattr(capture, "_action", action)

    with pytest.raises(RuntimeError, match="remained present"):
        capture._capture_delete_recreate_lifecycle(
            Path("unused"), client, "obj_BBBBBBBBBBBBBBBBBBBBBB"
        )

    assert actions == [(5, "delete")]


def test_capture_does_not_recreate_after_failed_delete_acknowledgement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    capture = _capture_module()
    actions: list[tuple[int, str]] = []

    def action(_root: Path, sequence: int, name: str) -> dict[str, Any]:
        actions.append((sequence, name))
        return {"sequence": sequence, "action": name, "passed": True, "deleted": False}

    client = SimpleNamespace(
        inspect_object=lambda **_kwargs: pytest.fail("inspection must not follow failed delete"),
        list_objects=lambda **_kwargs: pytest.fail("listing must not follow failed delete"),
    )
    monkeypatch.setattr(capture, "_action", action)

    with pytest.raises(RuntimeError, match="did not confirm"):
        capture._capture_delete_recreate_lifecycle(
            Path("unused"), client, "obj_BBBBBBBBBBBBBBBBBBBBBB"
        )

    assert actions == [(5, "delete")]


def test_capture_rejects_invalid_recreation_before_restart_can_be_requested(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    capture = _capture_module()
    actions: list[tuple[int, str]] = []

    def action(_root: Path, sequence: int, name: str) -> dict[str, Any]:
        actions.append((sequence, name))
        if name == "delete":
            return {"sequence": 5, "action": "delete", "passed": True, "deleted": True}
        return {
            "sequence": 6,
            "action": "recreate",
            "passed": True,
            "type_id": "Part::Cylinder",
        }

    stale_error = SimpleNamespace(
        code=capture.InspectionErrorCode.STALE_OBJECT_ID,
        retryable=False,
        message_code="stale_object_id",
        model_dump=lambda mode=None: {
            "schema_version": "inspection-error/0.1",
            "code": "STALE_OBJECT_ID",
            "retryable": False,
            "message_code": "stale_object_id",
        },
    )
    listings = iter(
        [
            SimpleNamespace(value=SimpleNamespace(objects=[]), error=None),
            SimpleNamespace(
                value=SimpleNamespace(
                    objects=[
                        SimpleNamespace(
                            internal_name="Cylinder",
                            type_id="Part::Cylinder",
                            object_id="obj_BBBBBBBBBBBBBBBBBBBBBB",
                        )
                    ]
                ),
                error=None,
            ),
        ]
    )
    client = SimpleNamespace(
        inspect_object=lambda **_kwargs: SimpleNamespace(
            request_id="runtime-stale", value=None, error=stale_error
        ),
        list_objects=lambda **_kwargs: next(listings),
    )
    monkeypatch.setattr(capture, "_action", action)

    with pytest.raises(RuntimeError, match="identity/type was invalid"):
        capture._capture_delete_recreate_lifecycle(
            Path("unused"), client, "obj_BBBBBBBBBBBBBBBBBBBBBB"
        )

    assert actions == [(5, "delete"), (6, "recreate")]


def test_validator_rejects_unsafe_paths_and_false_cleanup(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    _write_inventory(root)
    validator = _validator()
    environment = _payload("environment")
    environment["private_path"] = "C:\\Users\\someone\\fixture.FCStd"
    (root / "environment.json").write_text(json.dumps(environment), encoding="utf-8")
    with pytest.raises(validator.EvidenceValidationError, match="unsafe evidence"):
        validator.validate_evidence(root)

    (root / "environment.json").write_text(json.dumps(_payload("environment")), encoding="utf-8")
    cleanup = _payload("cleanup")
    cleanup["listener_after"] = True
    (root / "cleanup.json").write_text(json.dumps(cleanup), encoding="utf-8")
    with pytest.raises(validator.EvidenceValidationError, match="cleanup"):
        validator.validate_evidence(root)


@pytest.mark.parametrize(
    ("artifact", "mutation", "message"),
    [
        (
            "repeated-sequential",
            lambda value: value["observations"][1].__setitem__(
                "object_id", "obj_ZZZZZZZZZZZZZZZZZZZZZZ"
            ),
            "object identity changed",
        ),
        (
            "repeated-sequential",
            lambda value: value["observations"][1].__setitem__(
                "snapshot_id", value["observations"][0]["snapshot_id"]
            ),
            "not fresh",
        ),
        (
            "bounded-concurrent",
            lambda value: value["observations"][1].__setitem__(
                "response_request_id", "concurrent-00"
            ),
            "correlation",
        ),
        (
            "bounded-concurrent",
            _set_slow_observation,
            "deadline",
        ),
        (
            "byte-boundary",
            lambda value: value["bridge_probe"].__setitem__("exact_output_bytes", 65_535),
            "bridge boundary",
        ),
        (
            "byte-boundary",
            lambda value: value["public_probe"].__setitem__("adjacent_within_limit", True),
            "public boundary",
        ),
        (
            "identity-lifecycle",
            lambda value: value["label_observation"].__setitem__(
                "listed_object_id", "obj_ZZZZZZZZZZZZZZZZZZZZZZ"
            ),
            "identity lifecycle proof",
        ),
        (
            "identity-lifecycle",
            lambda value: value.__setitem__("label_preserved_id", False),
            "summary is not derived",
        ),
        (
            "identity-lifecycle",
            lambda value: value["delete_recreate_observation"]["delete_action"].__setitem__(
                "sequence", 4
            ),
            "action acknowledgement",
        ),
        (
            "identity-lifecycle",
            lambda value: value["delete_recreate_observation"].__setitem__(
                "original_object_id", "obj_ZZZZZZZZZZZZZZZZZZZZZZ"
            ),
            "stale correlation/error",
        ),
        (
            "identity-lifecycle",
            lambda value: value["delete_recreate_observation"]["old_id_inspection"].__setitem__(
                "requested_request_id", "wrong"
            ),
            "stale correlation/error",
        ),
        (
            "identity-lifecycle",
            lambda value: value["delete_recreate_observation"].__setitem__(
                "post_delete_internal_names",
                value["delete_recreate_observation"]["post_delete_internal_names"] + ["Cylinder"],
            ),
            "post-delete membership",
        ),
        (
            "identity-lifecycle",
            lambda value: value["delete_recreate_observation"]["old_id_inspection"][
                "error"
            ].__setitem__("code", "OBJECT_NOT_FOUND"),
            "stale correlation/error",
        ),
        (
            "identity-lifecycle",
            lambda value: value["delete_recreate_observation"]["old_id_inspection"].__setitem__(
                "response_request_id", "wrong"
            ),
            "stale correlation/error",
        ),
        (
            "identity-lifecycle",
            lambda value: value["delete_recreate_observation"].__setitem__(
                "recreated_object_id", value["delete_recreate_observation"]["original_object_id"]
            ),
            "identity lifecycle proof",
        ),
        (
            "identity-lifecycle",
            lambda value: value["delete_recreate_observation"].__setitem__(
                "recreated_type_id", "Part::Box"
            ),
            "recreated Cylinder metadata",
        ),
        (
            "identity-lifecycle",
            lambda value: value["restart_observation"].__setitem__(
                "post_restart_session_id", value["restart_observation"]["pre_restart_session_id"]
            ),
            "identity lifecycle proof",
        ),
        (
            "identity-lifecycle",
            lambda value: value["restart_observation"].__setitem__(
                "pre_restart_object_id", "obj_ZZZZZZZZZZZZZZZZZZZZZZ"
            ),
            "stale correlation/error",
        ),
        (
            "identity-lifecycle",
            lambda value: value["restart_observation"]["old_id_inspection"].__setitem__(
                "response_request_id", "wrong"
            ),
            "stale correlation/error",
        ),
        (
            "identity-lifecycle",
            lambda value: value["restart_observation"]["old_id_inspection"]["error"].__setitem__(
                "code", "OBJECT_NOT_FOUND"
            ),
            "stale correlation/error",
        ),
    ],
)
def test_validator_derives_runtime_observations(
    tmp_path: Path,
    artifact: str,
    mutation: Any,
    message: str,
) -> None:
    root = tmp_path / "evidence"
    _write_inventory(root)
    payload = _payload(artifact)
    mutation(payload)
    (root / f"{artifact}.json").write_text(json.dumps(payload), encoding="utf-8")

    validator = _validator()
    with pytest.raises(validator.EvidenceValidationError, match=message):
        validator.validate_evidence(root)


@pytest.mark.parametrize(
    ("object_name", "mutation"),
    [
        ("Box", lambda result: result["properties"].pop()),
        (
            "Box",
            lambda result: result["properties"][0].__setitem__("property_id", "wrong"),
        ),
        (
            "Box",
            lambda result: result["properties"][0]["value"].__setitem__("number", 31.0),
        ),
        ("Cylinder", lambda result: result["properties"].reverse()),
        (
            "Cylinder",
            lambda result: result["properties"][0]["value"].__setitem__("unit", "mm"),
        ),
        (
            "Cylinder",
            lambda result: result["properties"][0]["value"].__setitem__("display", "wrong deg"),
        ),
        (
            "Pad",
            lambda result: result["properties"][1].__setitem__(
                "value", {"kind": "quantity", "number": 1.0, "unit": "mm", "display": "1 mm"}
            ),
        ),
        (
            "Pad",
            lambda result: result["capability"].__setitem__("property_count", 2),
        ),
    ],
)
def test_validator_rejects_wrong_native_semantics(
    tmp_path: Path,
    object_name: str,
    mutation: Any,
) -> None:
    root = tmp_path / "evidence"
    _write_inventory(root)
    payload = _payload("native-fixtures")
    mutation(payload["objects"][object_name])
    (root / "native-fixtures.json").write_text(json.dumps(payload), encoding="utf-8")

    validator = _validator()
    with pytest.raises(validator.EvidenceValidationError, match="native (properties|capability)"):
        validator.validate_evidence(root)


@pytest.mark.parametrize("object_name", ["Body", "Sketch", "Group"])
def test_validator_rejects_metadata_only_property_leakage(
    tmp_path: Path,
    object_name: str,
) -> None:
    root = tmp_path / "evidence"
    _write_inventory(root)
    payload = _payload("native-fixtures")
    payload["objects"][object_name]["properties"] = [
        _validator()._EXPECTED_NATIVE["Pad"]["properties"][1]
    ]
    (root / "native-fixtures.json").write_text(json.dumps(payload), encoding="utf-8")

    validator = _validator()
    with pytest.raises(validator.EvidenceValidationError, match="native properties"):
        validator.validate_evidence(root)


@pytest.mark.parametrize(
    ("artifact", "mutation", "message"),
    [
        (
            "public-discovery",
            lambda value: value.__setitem__("targeted_inspection_compatible", False),
            "compatibility",
        ),
        (
            "public-discovery",
            lambda value: value["availability"].__setitem__("cadforge_inspect_object", False),
            "availability",
        ),
        (
            "public-mcp",
            lambda value: value["valid"]["data"].__setitem__(
                "object_ref", "obj_ZZZZZZZZZZZZZZZZZZZZZZ"
            ),
            "correlation",
        ),
        (
            "public-mcp",
            lambda value: value["unsupported"].__setitem__(
                "request_id", value["valid"]["request_id"]
            ),
            "unsupported contract|request correlation",
        ),
        (
            "public-mcp",
            lambda value: value["unsupported"]["error"].__setitem__("code", "INTERNAL_ERROR"),
            "unsupported contract",
        ),
        (
            "doctor",
            lambda value: value.__setitem__("targeted_capability", False),
            "targeted capability",
        ),
    ],
)
def test_validator_rejects_public_and_doctor_mismatch(
    tmp_path: Path,
    artifact: str,
    mutation: Any,
    message: str,
) -> None:
    root = tmp_path / "evidence"
    _write_inventory(root)
    payload = _payload(artifact)
    mutation(payload)
    (root / f"{artifact}.json").write_text(json.dumps(payload), encoding="utf-8")

    validator = _validator()
    with pytest.raises(validator.EvidenceValidationError, match=message):
        validator.validate_evidence(root)
