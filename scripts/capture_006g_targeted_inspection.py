"""Capture sanitized real-FreeCAD 006G targeted-inspection evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import anyio
from mcp import ClientSession, StdioServerParameters, stdio_client
from opencad_freecad_adapter import BridgeClient, BridgeSettings
from opencad_mcp.public_contract import MAX_PUBLIC_RESULT_BYTES
from opencad_mcp.setup.process import run_bounded_process
from opencad_mcp.tools.public_readonly import (
    _encode_public_structured_result,
    _public_structured_result_within_limit,
)
from opencad_protocol.envelope import ResponseEnvelope
from opencad_protocol.handshake import ConnectedConnectionStatus
from opencad_protocol.inspection_errors import InspectionErrorCode
from opencad_protocol.security import MAX_PAYLOAD_BYTES

REPOSITORY = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY / "apps" / "freecad_addon"))

from OpenCADBridge.bridge_server import _BridgeRequestHandler  # noqa: E402
from OpenCADBridge.response_encoding import encode_response_line  # noqa: E402

DEFAULT_EVIDENCE = REPOSITORY / "tests" / "evidence" / "targeted-object-inspection"
EXPECTED_TOOLS = [
    "cadforge_active_document",
    "cadforge_capabilities",
    "cadforge_dependencies",
    "cadforge_health",
    "cadforge_inspect_object",
    "cadforge_list_objects",
]
EXPECTED_FIXTURES = {
    "Box": "Part::Box",
    "Cylinder": "Part::Cylinder",
    "Body": "PartDesign::Body",
    "Sketch": "Sketcher::SketchObject",
    "Pad": "PartDesign::Pad",
    "Group": "App::DocumentObjectGroup",
    "Unsupported": "Part::Feature",
}


class _SendCapture:
    def __init__(self) -> None:
        self.data = b""

    def sendall(self, data: bytes) -> None:
        self.data += data


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=True, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _action(root: Path, sequence: int, action: str, *, timeout: float = 30.0) -> dict[str, Any]:
    request = root / "action-request.json"
    response = root / f"action-{sequence}.json"
    _write_json(request, {"sequence": sequence, "action": action})
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if response.is_file():
            payload = json.loads(response.read_text(encoding="utf-8"))
            if payload.get("passed") is not True:
                raise RuntimeError("FreeCAD runtime action failed")
            return payload
        time.sleep(0.05)
    raise TimeoutError("FreeCAD runtime action timed out")


def _client(port: int, token: str) -> BridgeClient:
    return BridgeClient(
        BridgeSettings(
            host="127.0.0.1",
            port=port,
            session_token=token,
            timeout_seconds=2.0,
        )
    )


def _stale_observation(
    outcome: Any,
    *,
    requested_object_id: Any,
    requested_request_id: str,
    stage: str,
) -> dict[str, Any]:
    error = outcome.error
    if (
        outcome.request_id != requested_request_id
        or outcome.value is not None
        or error is None
        or error.code is not InspectionErrorCode.STALE_OBJECT_ID
        or error.retryable is not False
        or error.message_code != "stale_object_id"
    ):
        raise RuntimeError(f"{stage} did not return the exact stale-object contract")
    return {
        "requested_object_id": str(requested_object_id),
        "requested_request_id": requested_request_id,
        "response_request_id": outcome.request_id,
        "value_present": outcome.value is not None,
        "error": error.model_dump(mode="json"),
    }


def _capture_delete_recreate_lifecycle(
    root: Path,
    client: BridgeClient,
    old_cylinder_id: Any,
) -> tuple[dict[str, Any], Any]:
    deleted = _action(root, 5, "delete")
    if deleted.get("deleted") is not True:
        raise RuntimeError("delete action did not confirm Cylinder removal")
    stale = client.inspect_object(object_id=old_cylinder_id, request_id="runtime-stale")
    stale_observation = _stale_observation(
        stale,
        requested_object_id=old_cylinder_id,
        requested_request_id="runtime-stale",
        stage="post-delete inspection",
    )
    after_delete = client.list_objects(request_id="runtime-list-delete")
    if after_delete.value is None:
        error = after_delete.error
        if error is None:
            raise RuntimeError("post-delete listing failed without a typed error")
        diagnostic = json.dumps(
            deleted.get("lifecycle_diagnostic", {}),
            ensure_ascii=True,
            sort_keys=True,
            separators=(",", ":"),
        )
        raise RuntimeError(
            "post-delete listing failed: "
            f"{error.code.value}/{error.message_code}; lifecycle={diagnostic}"
        )
    deleted_names = sorted(item.internal_name for item in after_delete.value.objects)
    if "Cylinder" in deleted_names:
        raise RuntimeError("Cylinder remained present after delete")

    recreated_action = _action(root, 6, "recreate")
    if recreated_action.get("type_id") != "Part::Cylinder":
        raise RuntimeError("recreate action did not create a native Cylinder")
    after_recreate = client.list_objects(request_id="runtime-list-recreate")
    if after_recreate.value is None:
        raise RuntimeError("post-recreate listing failed")
    recreated_matches = [
        item for item in after_recreate.value.objects if item.internal_name == "Cylinder"
    ]
    if len(recreated_matches) != 1:
        raise RuntimeError("post-recreate listing did not contain exactly one Cylinder")
    recreated = recreated_matches[0]
    if recreated.type_id != "Part::Cylinder" or recreated.object_id == old_cylinder_id:
        raise RuntimeError("recreated Cylinder identity/type was invalid")

    return (
        {
            "original_object_id": str(old_cylinder_id),
            "delete_action": {
                "sequence": deleted.get("sequence"),
                "action": deleted.get("action"),
                "passed": deleted.get("passed"),
                "deleted": deleted.get("deleted"),
            },
            "post_delete_internal_names": deleted_names,
            "old_id_inspection": stale_observation,
            "recreate_action": {
                "sequence": recreated_action.get("sequence"),
                "action": recreated_action.get("action"),
                "passed": recreated_action.get("passed"),
                "type_id": recreated_action.get("type_id"),
            },
            "recreated_internal_name": recreated.internal_name,
            "recreated_type_id": recreated.type_id,
            "recreated_object_id": str(recreated.object_id),
        },
        recreated,
    )


async def _public_calls(
    executable: Path,
    box_id: str,
    unsupported_id: str,
) -> dict[str, Any]:
    parameters = StdioServerParameters(
        command=str(executable),
        args=[],
        cwd=str(REPOSITORY),
        env=dict(os.environ),
    )
    async with stdio_client(parameters) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            discovery = await session.list_tools()
            names = sorted(tool.name for tool in discovery.tools)
            capabilities = await session.call_tool("cadforge_capabilities", {})
            valid = await session.call_tool(
                "cadforge_inspect_object",
                {"object_ref": box_id},
            )
            unsupported = await session.call_tool(
                "cadforge_inspect_object",
                {"object_ref": unsupported_id},
            )
    return {
        "tools": names,
        "capabilities": capabilities.structuredContent,
        "valid": valid.structuredContent,
        "valid_error": bool(valid.isError),
        "unsupported": unsupported.structuredContent,
        "unsupported_error": bool(unsupported.isError),
    }


def _latencies(values: list[float]) -> dict[str, float]:
    return {
        "min": round(min(values), 3),
        "median": round(statistics.median(values), 3),
        "max": round(max(values), 3),
    }


def _observation_latency_summary(observations: list[dict[str, Any]]) -> dict[str, float]:
    return _latencies([float(item["latency_ms"]) for item in observations])


def _sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _bridge_boundary_probe() -> dict[str, Any]:
    def envelope(padding: int) -> ResponseEnvelope:
        return ResponseEnvelope(
            protocol_version="0.1",
            request_id="boundary",
            ok=True,
            result={"padding": "x" * padding},
            error=None,
        )

    base = len(encode_response_line(envelope(0)))
    filler = MAX_PAYLOAD_BYTES - base
    exact_envelope = envelope(filler)
    adjacent_envelope = envelope(filler + 1)
    exact_input = encode_response_line(exact_envelope)
    adjacent_input = encode_response_line(adjacent_envelope)

    exact_socket = _SendCapture()
    exact_handler = object.__new__(_BridgeRequestHandler)
    exact_handler.request = exact_socket
    exact_handler._write_response(exact_envelope)

    adjacent_socket = _SendCapture()
    adjacent_handler = object.__new__(_BridgeRequestHandler)
    adjacent_handler.request = adjacent_socket
    adjacent_handler._write_response(adjacent_envelope)
    adjacent_output = json.loads(adjacent_socket.data)
    return {
        "filler_bytes": filler,
        "exact_input_bytes": len(exact_input),
        "exact_input_sha256": _sha256(exact_input),
        "exact_output_bytes": len(exact_socket.data),
        "exact_output_sha256": _sha256(exact_socket.data),
        "adjacent_input_bytes": len(adjacent_input),
        "adjacent_input_sha256": _sha256(adjacent_input),
        "adjacent_output_bytes": len(adjacent_socket.data),
        "adjacent_error_code": adjacent_output["error"]["code"],
    }


def _public_boundary_probe() -> dict[str, Any]:
    base = len(_encode_public_structured_result({"padding": ""}))
    filler = MAX_PUBLIC_RESULT_BYTES - base
    exact = _encode_public_structured_result({"padding": "x" * filler})
    adjacent = _encode_public_structured_result({"padding": "x" * (filler + 1)})
    return {
        "filler_bytes": filler,
        "exact_bytes": len(exact),
        "exact_sha256": _sha256(exact),
        "exact_within_limit": _public_structured_result_within_limit({"padding": "x" * filler}),
        "adjacent_bytes": len(adjacent),
        "adjacent_sha256": _sha256(adjacent),
        "adjacent_within_limit": _public_structured_result_within_limit(
            {"padding": "x" * (filler + 1)}
        ),
    }


def capture(
    *,
    root: Path,
    evidence_root: Path,
    port: int,
    token: str,
    bundle_manifest: Path,
) -> int:
    evidence_root.mkdir(parents=True, exist_ok=True)
    client = _client(port, token)
    status = client.get_connection_status(request_id="runtime-handshake")
    if not isinstance(status, ConnectedConnectionStatus):
        raise RuntimeError("real bridge handshake failed")
    no_active = client.get_active_document(request_id="runtime-no-active")
    if (
        no_active.error is None
        or no_active.error.code is not InspectionErrorCode.NO_ACTIVE_DOCUMENT
    ):
        raise RuntimeError("no-active-document fixture failed")

    _action(root, 1, "empty")
    empty_listing = client.list_objects(request_id="runtime-list-empty")
    if empty_listing.value is None or empty_listing.value.objects:
        raise RuntimeError("empty-document fixture failed")

    created = _action(root, 2, "populate")
    before_state = created["state"]
    listing = client.list_objects(request_id="runtime-list")
    if listing.value is None:
        raise RuntimeError("real object listing failed")
    objects = {item.internal_name: item for item in listing.value.objects}
    if any(name not in objects for name in EXPECTED_FIXTURES):
        raise RuntimeError("real native fixture inventory is incomplete")
    if any(objects[name].type_id != type_id for name, type_id in EXPECTED_FIXTURES.items()):
        raise RuntimeError("real native fixture TypeId is unexpected")

    inspections: dict[str, Any] = {}
    for name in ("Box", "Cylinder", "Body", "Sketch", "Pad", "Group"):
        outcome = client.inspect_object(
            object_id=objects[name].object_id,
            request_id=f"runtime-{name.lower()}",
        )
        if outcome.value is None:
            raise RuntimeError("real supported native fixture failed inspection")
        inspections[name] = outcome.value.model_dump(mode="json")
    unsupported_internal = client.inspect_object(
        object_id=objects["Unsupported"].object_id,
        request_id="runtime-unsupported",
    )
    if unsupported_internal.error is None:
        raise RuntimeError("unsupported real fixture did not fail closed")

    sequential_latencies: list[float] = []
    sequential_observations: list[dict[str, Any]] = []
    for index in range(100):
        started = time.perf_counter()
        outcome = client.inspect_object(
            object_id=objects["Box"].object_id,
            request_id=f"sequential-{index:03d}",
        )
        sequential_latencies.append((time.perf_counter() - started) * 1000)
        if outcome.value is None:
            raise RuntimeError("sequential targeted inspection failed")
        sequential_observations.append(
            {
                "requested_request_id": f"sequential-{index:03d}",
                "response_request_id": outcome.request_id,
                "object_id": str(outcome.value.object_id),
                "snapshot_id": str(outcome.value.snapshot_id),
                "latency_ms": round(sequential_latencies[-1], 3),
            }
        )

    def concurrent_call(index: int) -> dict[str, Any]:
        started = time.perf_counter()
        request_id = f"concurrent-{index:02d}"
        outcome = _client(port, token).inspect_object(
            object_id=objects["Box"].object_id,
            request_id=request_id,
        )
        elapsed = (time.perf_counter() - started) * 1000
        if outcome.value is None:
            raise RuntimeError("concurrent targeted inspection failed")
        return {
            "requested_request_id": request_id,
            "response_request_id": outcome.request_id,
            "object_id": str(outcome.value.object_id),
            "snapshot_id": str(outcome.value.snapshot_id),
            "latency_ms": round(elapsed, 3),
        }

    with ThreadPoolExecutor(max_workers=12) as executor:
        concurrent = list(executor.map(concurrent_call, range(12)))

    after_reads = _action(root, 3, "snapshot")["state"]
    if before_state != after_reads:
        raise RuntimeError("read-only runtime calls changed observable CAD state")

    public = anyio.run(
        _public_calls,
        REPOSITORY / ".venv" / "Scripts" / "opencad-mcp.exe",
        str(objects["Box"].object_id),
        str(objects["Unsupported"].object_id),
    )
    if public["tools"] != EXPECTED_TOOLS:
        raise RuntimeError("real public discovery is not exact")
    valid_public = public["valid"]
    unsupported_public = public["unsupported"]
    if (
        public["valid_error"]
        or not public["unsupported_error"]
        or unsupported_public["error"]["code"] != "OPERATION_UNAVAILABLE"
    ):
        raise RuntimeError("real public targeted calls failed")

    _action(root, 4, "label")
    after_label = client.list_objects(request_id="runtime-list-label")
    if after_label.value is None:
        raise RuntimeError("post-label listing failed")
    label_objects = {item.internal_name: item for item in after_label.value.objects}
    label_box = label_objects["Box"]
    label_preserved = label_box.object_id == objects["Box"].object_id

    old_cylinder_id = objects["Cylinder"].object_id
    delete_recreate, recreated = _capture_delete_recreate_lifecycle(root, client, old_cylinder_id)

    old_session = str(listing.value.identity_session_id)
    old_box_id = objects["Box"].object_id
    restarted = _action(root, 7, "restart")
    new_port = int(restarted["port"])
    os.environ["OPENCAD_BRIDGE_PORT"] = str(new_port)
    restarted_client = _client(new_port, token)
    post_restart_stale = restarted_client.inspect_object(
        object_id=old_box_id,
        request_id="runtime-restart-stale",
    )
    restarted_listing = restarted_client.list_objects(request_id="runtime-restart-list")
    if restarted_listing.value is None:
        raise RuntimeError("post-restart listing failed")
    restart_stale_observation = _stale_observation(
        post_restart_stale,
        requested_object_id=old_box_id,
        requested_request_id="runtime-restart-stale",
        stage="post-restart inspection",
    )
    new_session = str(restarted_listing.value.identity_session_id)
    if new_session == old_session:
        raise RuntimeError("bridge restart did not rotate the identity session")

    doctor_executable = REPOSITORY / ".venv" / "Scripts" / "cadforge.exe"
    doctor_process = run_bounded_process(
        (
            str(doctor_executable),
            "doctor",
            "--format",
            "json",
            "--bundle-manifest",
            str(bundle_manifest),
            "--timeout",
            "5",
        ),
        timeout_seconds=30,
        cwd=REPOSITORY,
        environment=os.environ,
        max_output_bytes=262_144,
    )
    if doctor_process.returncode not in {0, 1} or doctor_process.timed_out:
        raise RuntimeError("installed-state doctor failed")
    doctor = json.loads(doctor_process.stdout)
    doctor_checks = {item["check_id"]: item["status"] for item in doctor["checks"]}
    alignment = doctor_checks.get("versions.alignment")
    if alignment not in {"healthy", "warning"}:
        raise RuntimeError("doctor version alignment failed")

    targeted_bridge_observed_max = max(
        len(json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode("utf-8") + b"\n")
        for value in inspections.values()
    )
    targeted_public_observed_max = len(
        json.dumps(valid_public, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
    )
    capability_data = public["capabilities"]["data"]
    public_availability = {item["name"]: item["available"] for item in capability_data["tools"]}
    artifacts = {
        "environment": {
            "versions": {
                "cadforge": "0.8.0",
                "bridge": status.bridge_version,
                "protocol": status.protocol_version,
                "freecad": status.freecad_version,
            }
        },
        "public-discovery": {
            "tools": public["tools"],
            "targeted_capability": "targeted_object_inspection" in status.capabilities,
            "targeted_inspection_compatible": capability_data["targeted_inspection_compatible"],
            "availability": public_availability,
        },
        "native-fixtures": {
            "type_ids": sorted(EXPECTED_FIXTURES.values()),
            "property_kinds": sorted(
                {
                    entry["value"]["kind"]
                    for value in inspections.values()
                    for entry in value["properties"]
                }
            ),
            "units": sorted(
                {
                    entry["value"]["unit"]
                    for value in inspections.values()
                    for entry in value["properties"]
                    if entry["value"]["kind"] == "quantity"
                }
            ),
            "unsupported_type_code": unsupported_public["error"]["code"],
            "no_active_document": no_active.error.code.value,
            "empty_document": empty_listing.value.total_object_count == 0,
            "targeted_limit": capability_data["limits"]["max_targeted_properties"],
            "objects": inspections,
            "unsupported_internal": {
                "code": unsupported_internal.error.code.value,
                "message_code": unsupported_internal.error.message_code,
            },
        },
        "identity-lifecycle": {
            "label_observation": {
                "internal_name": label_box.internal_name,
                "original_object_id": str(objects["Box"].object_id),
                "listed_object_id": str(label_box.object_id),
            },
            "delete_recreate_observation": delete_recreate,
            "restart_observation": {
                "action": {
                    "sequence": restarted.get("sequence"),
                    "action": restarted.get("action"),
                    "passed": restarted.get("passed"),
                },
                "pre_restart_session_id": old_session,
                "post_restart_session_id": new_session,
                "pre_restart_object_id": str(old_box_id),
                "old_id_inspection": restart_stale_observation,
            },
            "label_preserved_id": label_preserved,
            "deleted_absent_before_recreate": "Cylinder"
            not in delete_recreate["post_delete_internal_names"],
            "delete_recreate_rotated_id": recreated.object_id != old_cylinder_id,
            "old_id_stale": delete_recreate["old_id_inspection"]["error"]["code"]
            == "STALE_OBJECT_ID",
            "restart_rotated_session": new_session != old_session,
            "pre_restart_id_stale": restart_stale_observation["error"]["code"] == "STALE_OBJECT_ID",
        },
        "repeated-sequential": {
            "count": 100,
            "requested_object_id": str(objects["Box"].object_id),
            "observations": sequential_observations,
            "latency_ms": _observation_latency_summary(sequential_observations),
        },
        "bounded-concurrent": {
            "count": 12,
            "requested_object_id": str(objects["Box"].object_id),
            "deadline_seconds": 2.0,
            "observations": concurrent,
            "latency_ms": _observation_latency_summary(concurrent),
        },
        "byte-boundary": {
            "ceiling": 65_536,
            "targeted_bridge_observed_max": targeted_bridge_observed_max,
            "targeted_public_observed_max": targeted_public_observed_max,
            "bridge_probe": _bridge_boundary_probe(),
            "public_probe": _public_boundary_probe(),
        },
        "public-mcp": {
            "requested_object_ref": str(objects["Box"].object_id),
            "valid_error": public["valid_error"],
            "valid": valid_public,
            "unsupported_error": public["unsupported_error"],
            "unsupported": unsupported_public,
        },
        "doctor": {
            "check_count": len(doctor["checks"]),
            "schema_version": doctor["schema"],
            "alignment": alignment,
            "targeted_capability": "targeted_object_inspection" in status.capabilities,
            "development_provenance": alignment == "warning",
        },
        "non-mutation": {
            "observed_equal": before_state == after_reads,
            "compared": sorted(before_state),
            "not_observable": ["transaction_history", "recompute_counter"],
        },
    }
    for name, body in artifacts.items():
        payload = {"schema": f"cadforge.006g-{name}/0.1", "passed": True, **body}
        _write_json(evidence_root / f"{name}.json", payload)

    manifest_path = evidence_root / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for entry in manifest["artifacts"]:
        if entry["name"] in artifacts:
            entry["status"] = "passed"
    _write_json(manifest_path, manifest)
    return new_port


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-root", type=Path, required=True)
    parser.add_argument("--evidence-root", type=Path, default=DEFAULT_EVIDENCE)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--bundle-manifest", type=Path, required=True)
    arguments = parser.parse_args()
    token = os.environ.get("OPENCAD_BRIDGE_TOKEN", "")
    if not token:
        raise SystemExit("runtime credential is unavailable")
    new_port = capture(
        root=arguments.runtime_root,
        evidence_root=arguments.evidence_root,
        port=arguments.port,
        token=token,
        bundle_manifest=arguments.bundle_manifest,
    )
    print(json.dumps({"passed": True, "restart_port": new_port}, sort_keys=True))


if __name__ == "__main__":
    main()
