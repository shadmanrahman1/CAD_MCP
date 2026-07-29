from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any


def _validator() -> Any:
    path = Path("scripts/validate_dependency_inspection_evidence.py")
    spec = importlib.util.spec_from_file_location("dependency_evidence_validator", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _id(prefix: str, value: int) -> str:
    return f"{prefix}{value:022d}"


def _response(
    *,
    node_count: int,
    edges: list[tuple[int, int]],
    total_object_count: int | None = None,
    known_relations: list[tuple[int, int]] | None = None,
    request_id: str = "evidence-request",
    label: str = "Object",
    type_id: str = "Part::Feature",
) -> tuple[dict[str, Any], dict[str, Any]]:
    document_id = _id("doc_", 1)
    nodes = [
        {
            "object_id": _id("obj_", index + 1),
            "document_id": document_id,
            "label": f"{label}{index}",
            "type_id": type_id,
        }
        for index in range(node_count)
    ]
    nodes.sort(key=lambda item: item["object_id"])
    wire_edges = [
        {
            "source_object_id": _id("obj_", source + 1),
            "target_object_id": _id("obj_", target + 1),
            "relation": "depends_on",
        }
        for source, target in edges
    ]
    wire_edges.sort(
        key=lambda item: (
            item["source_object_id"],
            item["target_object_id"],
            item["relation"],
        )
    )
    total = node_count if total_object_count is None else total_object_count
    captured_relations = edges if known_relations is None else known_relations
    known = len(set(captured_relations))
    omitted_nodes = total - node_count
    omitted_edges = known - len(wire_edges)
    result = {
        "schema_version": "dependency-graph/0.1",
        "document_id": document_id,
        "snapshot_id": _id("snap_", 1),
        "edge_direction": "dependent_to_dependency",
        "nodes": nodes,
        "edges": wire_edges,
        "page": {
            "limit": 500,
            "returned_count": node_count,
            "pagination_supported": False,
            "next_cursor": None,
        },
        "truncation": {
            "truncated": omitted_nodes > 0 or omitted_edges > 0,
            "object_limit_reached": omitted_nodes > 0,
            "edge_limit_reached": omitted_edges > 0,
            "omitted_node_count": omitted_nodes if omitted_nodes else None,
            "omitted_edge_count": omitted_edges if omitted_edges else None,
        },
        "ordering": "object_id_ascending",
    }
    response = {
        "protocol_version": "0.1",
        "request_id": request_id,
        "ok": True,
        "result": result,
        "error": None,
    }
    return response, {
        "total_object_count": total,
        "returned_native_object_ids": [_id("obj_", index + 1) for index in range(node_count)],
        "known_direct_relations": [
            {
                "source_native_index": source,
                "target_native_index": target,
            }
            for source, target in sorted(set(captured_relations))
        ],
    }


def _line_bytes(payload: dict[str, Any]) -> int:
    return len(
        json.dumps(
            payload,
            separators=(",", ":"),
            ensure_ascii=True,
            allow_nan=False,
        ).encode()
        + b"\n"
    )


def _boundary_pair() -> dict[str, Any]:
    edges: list[tuple[int, int]] = []
    accepted, _capture = _response(
        node_count=500,
        edges=edges,
        request_id="boundary-request",
        label="N",
        type_id="X",
    )
    assert _line_bytes(accepted) <= 65_536
    for source in range(500):
        for target in range(500):
            if source == target:
                continue
            edges.append((source, target))
            candidate, _capture = _response(
                node_count=500,
                edges=edges,
                request_id="boundary-request",
                label="N",
                type_id="X",
            )
            if _line_bytes(candidate) > 65_536:
                return {
                    "accepted_response": accepted,
                    "next_candidate_response": candidate,
                    "accepted_line_bytes_including_newline": _line_bytes(accepted),
                    "next_line_bytes_including_newline": _line_bytes(candidate),
                }
            accepted = candidate
    raise AssertionError("synthetic boundary was not reached")


def _dense_relation_fingerprint() -> list[dict[str, int]]:
    relations: list[dict[str, int]] = []
    for source in range(500):
        for target in range(500):
            if source == target:
                continue
            relations.append(
                {
                    "source_native_index": source,
                    "target_native_index": target,
                }
            )
            if len(relations) == 2_001:
                return relations
    raise AssertionError("synthetic dense relation fingerprint was not reached")


def _base(fixture: str) -> dict[str, Any]:
    return {
        "fixture": fixture,
        "operation": "document.get_dependency_graph",
        "protocol_version": "0.1",
        "freecad_version": "1.1.1",
        "status": "pass",
    }


def _graph_fixture(
    fixture: str,
    *,
    node_count: int,
    edges: list[tuple[int, int]],
) -> dict[str, Any]:
    response, capture = _response(node_count=node_count, edges=edges)
    return {
        **_base(fixture),
        "response": response,
        "capture": capture,
        "response_line_bytes_including_newline": _line_bytes(response),
    }


def _sample(index: int) -> dict[str, Any]:
    return {
        "request_id": f"request-{index}",
        "document_id": _id("doc_", 1),
        "snapshot_id": _id("snap_", index + 1),
        "object_ids": [_id("obj_", 1), _id("obj_", 2)],
        "elapsed_ms": index + 1,
    }


def _valid_payload(fixture: str) -> dict[str, Any]:
    if fixture == "environment":
        return {
            **_base(fixture),
            "freecad_python_version": "3.11.14",
            "occt_version": "7.8.1",
            "pyside_version": "6.8.3",
            "qt_version": "6.8.3",
            "operating_system": "Microsoft Windows 11",
            "architecture": "x86_64",
            "staged_addon_hashes_match": True,
            "commands_registered": True,
            "listener_count": 1,
            "runtime_error_count": 0,
        }
    if fixture == "api_capability_map":
        return {
            **_base(fixture),
            "production_api": "OutList",
            "out_list_present": True,
            "out_list_exact_builtin_sequence": True,
            "direct_non_recursive_observation": True,
            "reads_non_mutating": True,
            "callback_revision_advanced": True,
            "in_list_read_by_production": False,
            "recursive_api_read_by_production": False,
        }
    if fixture == "no_active_document":
        response = {
            "protocol_version": "0.1",
            "request_id": "no-active",
            "ok": False,
            "result": None,
            "error": {
                "schema_version": "inspection-error/0.1",
                "code": "NO_ACTIVE_DOCUMENT",
                "retryable": True,
                "message_code": "no_active_document",
            },
        }
        return {
            **_base(fixture),
            "response": response,
            "response_line_bytes_including_newline": _line_bytes(response),
        }
    if fixture == "empty_document":
        return _graph_fixture(fixture, node_count=0, edges=[])
    if fixture == "empty_graph":
        return _graph_fixture(fixture, node_count=0, edges=[])
    if fixture == "isolated_objects":
        return _graph_fixture(fixture, node_count=2, edges=[])
    if fixture == "one_edge":
        return _graph_fixture(fixture, node_count=2, edges=[(1, 0)])
    if fixture == "heterogeneous_graph":
        return _graph_fixture(fixture, node_count=3, edges=[(1, 0)])
    if fixture == "outlist_semantics":
        return {
            **_graph_fixture(fixture, node_count=3, edges=[(1, 0), (2, 1)]),
            "semantic_scope": "default_direct_outlist_only",
            "transitive_read": False,
        }
    if fixture == "outside_prefix_target":
        response, capture = _response(
            node_count=1,
            edges=[],
            total_object_count=2,
            known_relations=[(0, 1)],
        )
        return {
            **_base(fixture),
            "response": response,
            "capture": capture,
            "response_line_bytes_including_newline": _line_bytes(response),
            "outside_target_id_issued": False,
        }
    if fixture == "duplicate_dedup":
        return {
            **_graph_fixture(fixture, node_count=2, edges=[(1, 0)]),
            "raw_relation_count": 2,
        }
    if fixture in {"partdesign_chain", "group_container", "app_link"}:
        return _graph_fixture(fixture, node_count=3, edges=[(1, 0), (2, 1)])
    if fixture == "identity_lifecycle":
        return {
            **_base(fixture),
            "before": {
                "document_id": _id("doc_", 1),
                "object_id": _id("obj_", 1),
                "snapshot_id": _id("snap_", 1),
            },
            "after_label_change": {
                "document_id": _id("doc_", 1),
                "object_id": _id("obj_", 1),
                "snapshot_id": _id("snap_", 2),
            },
            "after_delete_recreate": {
                "document_id": _id("doc_", 1),
                "object_id": _id("obj_", 2),
                "snapshot_id": _id("snap_", 3),
            },
            "graph_list_ids_aligned": True,
            "name_change_invalidated_identity": True,
            "callback_revision_advanced": True,
        }
    if fixture == "label_rename":
        return {
            **_base(fixture),
            "before": {
                "object_id": _id("obj_", 1),
                "snapshot_id": _id("snap_", 1),
            },
            "after": {
                "object_id": _id("obj_", 1),
                "snapshot_id": _id("snap_", 2),
            },
            "label_changed": True,
        }
    if fixture == "delete_recreate":
        return {
            **_base(fixture),
            "before": {"object_id": _id("obj_", 1)},
            "after": {"object_id": _id("obj_", 2)},
            "old_id_reappeared": False,
            "lifecycle_epoch_changed": True,
        }
    if fixture in {"repeated_100", "concurrent_burst"}:
        count = 100 if fixture == "repeated_100" else 12
        samples = [_sample(index) for index in range(count)]
        elapsed = [sample["elapsed_ms"] for sample in samples]
        return {
            **_base(fixture),
            "request_count": count,
            "success_count": count,
            "samples": samples,
            "total_elapsed_ms": sum(elapsed),
            "maximum_elapsed_ms": max(elapsed),
            "deadlock_detected": False,
        }
    if fixture == "bounds":
        high_node_response, high_node_capture = _response(
            node_count=500,
            edges=[],
            total_object_count=501,
            label="N",
            type_id="X",
            request_id="high-node",
        )
        return {
            **_base(fixture),
            "high_node": {
                "status": "reproduced",
                "total_object_count": 501,
                "returned_node_count": 500,
                "response": high_node_response,
                "capture": high_node_capture,
                "response_line_bytes_including_newline": _line_bytes(high_node_response),
            },
            "high_edge": {
                "status": "reproduced",
                "known_edge_count": 2_001,
                "returned_edge_count": 2_000,
                "omitted_edge_count": 1,
                "known_direct_relations": _dense_relation_fingerprint(),
            },
            "byte_boundary": _boundary_pair(),
            "relation_source_limit": 500,
            "relation_phase_limit": 4_096,
        }
    if fixture == "edge_limit":
        return {
            **_base(fixture),
            "high_edge": {
                "status": "reproduced",
                "known_edge_count": 2_001,
                "returned_edge_count": 2_000,
                "omitted_edge_count": 1,
                "known_direct_relations": _dense_relation_fingerprint(),
            },
        }
    if fixture == "response_size_boundary":
        return {
            **_base(fixture),
            **_boundary_pair(),
            "single_write_count": 1,
            "oversize_write_count": 0,
        }
    if fixture == "callback":
        return {
            **_base(fixture),
            "binding_attached": True,
            "callback_on_gui_thread": True,
            "revision_advanced": True,
            "label_preserved_object_id": True,
            "name_invalidated_object_id": True,
            "stop_detached_binding": True,
            "old_generation_isolated": True,
        }
    if fixture in {"restart", "restart_identity"}:
        return {
            **_base(fixture),
            "before": {
                "identity_session_id": _id("ids_", 1),
                "document_id": _id("doc_", 1),
                "object_id": _id("obj_", 1),
            },
            "after": {
                "identity_session_id": _id("ids_", 2),
                "document_id": _id("doc_", 2),
                "object_id": _id("obj_", 2),
            },
            "coordinator_changed": True,
            "observer_changed": True,
            "dispatcher_changed": True,
            "server_changed": True,
            "old_generation_result_delivered": False,
            "listener_count_after_stop": 0,
            "observer_detached": True,
            "process_cleanup_complete": True,
        }
    if fixture in {"non_mutation_before", "non_mutation_after"}:
        observations = {
            "active_document": "fixture",
            "document_name": "Unnamed",
            "document_label": "Fixture",
            "object_count": 3,
            "native_membership_order": ["Sketch", "Pad", "Box"],
            "direct_relationship_fingerprint": ["Pad>Sketch"],
            "modified_state": False,
            "gui_selection": [],
            "active_workbench": "OpenCADBridgeWorkbench",
            "recompute_state": "unknown",
            "undo_transaction_state": "not_observable",
        }
        payload = {
            **_base(fixture),
            "comparison_id": "dependency-comparison",
            "observations": observations,
        }
        if fixture == "non_mutation_after":
            payload.update(
                {
                    "mutation_detected": False,
                    "observable_differences": [],
                }
            )
        return payload
    raise AssertionError(f"unknown fixture {fixture}")


def _valid_report() -> str:
    return "\n".join(
        (
            "# 006E Real FreeCAD Manual Test Report",
            "## API capability map",
            "Pinned API observations recorded.",
            "## Fixture results",
            "All mandatory fixtures recorded.",
            "## Before and after comparison",
            "No observable state changed.",
            "## Bounds and latency",
            "Bounds were measured.",
            "## Cleanup",
            "Listener cleanup: PASS",
            "Observer detach: PASS",
            "Process cleanup: PASS",
            "Runtime errors: NONE",
            "## Evidence scan",
            "Evidence scan command: rg <context-aware-redacted-patterns>",
            "Evidence scan result: PASS",
            "## Final result",
            "Final result: PASS",
            "",
        )
    )


def _write_valid_evidence(validator: Any, root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    for filename, fixture in validator.REQUIRED_JSON_FIXTURES.items():
        (root / filename).write_text(
            json.dumps(_valid_payload(fixture), indent=2),
            encoding="utf-8",
        )
    (root / validator.REQUIRED_REPORT).write_text(_valid_report(), encoding="utf-8")


def test_complete_recomputable_evidence_passes() -> None:
    validator = _validator()
    evidence_dir = Path("tests/evidence/dependency-inspection")

    if evidence_dir.exists():
        assert validator.validate_evidence(evidence_dir, allow_pending=True) == []


def test_synthetic_complete_evidence_passes(tmp_path: Path) -> None:
    validator = _validator()
    _write_valid_evidence(validator, tmp_path)

    assert validator.validate_evidence(tmp_path) == []


def test_complete_pending_inventory_blocks_freeze_but_passes_readiness(
    tmp_path: Path,
) -> None:
    validator = _validator()
    tmp_path.mkdir(parents=True, exist_ok=True)
    for filename, fixture in validator.REQUIRED_JSON_FIXTURES.items():
        (tmp_path / filename).write_text(
            json.dumps(
                {
                    "fixture": fixture,
                    "status": validator.PENDING_MARKER,
                }
            ),
            encoding="utf-8",
        )
    (tmp_path / validator.REQUIRED_REPORT).write_text(
        f"# Pending\n\n{validator.PENDING_MARKER}\n",
        encoding="utf-8",
    )

    assert validator.validate_evidence(tmp_path, allow_pending=True) == []
    assert any(error.startswith("pending:") for error in validator.validate_evidence(tmp_path))


def test_mutated_graph_and_runtime_facts_are_recomputed(tmp_path: Path) -> None:
    validator = _validator()
    _write_valid_evidence(validator, tmp_path)
    environment_path = tmp_path / "environment.json"
    environment = json.loads(environment_path.read_text(encoding="utf-8"))
    environment["freecad_version"] = "9.9.9"
    environment_path.write_text(json.dumps(environment), encoding="utf-8")

    graph_path = tmp_path / "partdesign-chain.json"
    graph = json.loads(graph_path.read_text(encoding="utf-8"))
    graph["response"]["result"]["edges"][0]["target_object_id"] = _id("obj_", 999)
    graph["response_line_bytes_including_newline"] = 1
    graph_path.write_text(json.dumps(graph), encoding="utf-8")

    errors = validator.validate_evidence(tmp_path)
    assert "invalid_field:environment.json:freecad_version" in errors
    assert "invalid_schema:partdesign-chain.json:response" in errors


def test_false_counts_identity_and_non_mutation_cannot_pass(tmp_path: Path) -> None:
    validator = _validator()
    _write_valid_evidence(validator, tmp_path)

    repeated_path = tmp_path / "repeated-100-summary.json"
    repeated = json.loads(repeated_path.read_text(encoding="utf-8"))
    repeated["success_count"] = 99
    repeated_path.write_text(json.dumps(repeated), encoding="utf-8")

    identity_path = tmp_path / "identity-lifecycle-summary.json"
    identity = json.loads(identity_path.read_text(encoding="utf-8"))
    identity["after_delete_recreate"]["object_id"] = identity["before"]["object_id"]
    identity_path.write_text(json.dumps(identity), encoding="utf-8")

    after_path = tmp_path / "non-mutation-after.json"
    after = json.loads(after_path.read_text(encoding="utf-8"))
    after["observations"]["object_count"] = 4
    after_path.write_text(json.dumps(after), encoding="utf-8")

    errors = validator.validate_evidence(tmp_path)
    assert "invalid_relation:repeated-100-summary.json:success_count" in errors
    assert "invalid_relation:identity-lifecycle-summary.json:recreated_object_id_reused" in errors
    assert "observation_mismatch:non-mutation" in errors


def test_missing_high_edge_cleanup_and_manual_pass_are_rejected(tmp_path: Path) -> None:
    validator = _validator()
    _write_valid_evidence(validator, tmp_path)

    bounds_path = tmp_path / "bounds-summary.json"
    bounds = json.loads(bounds_path.read_text(encoding="utf-8"))
    bounds["high_edge"] = {}
    bounds_path.write_text(json.dumps(bounds), encoding="utf-8")

    restart_path = tmp_path / "restart-summary.json"
    restart = json.loads(restart_path.read_text(encoding="utf-8"))
    restart["listener_count_after_stop"] = 1
    restart_path.write_text(json.dumps(restart), encoding="utf-8")

    report_path = tmp_path / validator.REQUIRED_REPORT
    report_path.write_text(
        _valid_report().replace("Final result: PASS", "Final result: FAIL"),
        encoding="utf-8",
    )

    errors = validator.validate_evidence(tmp_path)
    assert "invalid_field:bounds-summary.json:high_edge.status" in errors
    assert "invalid_field:restart-summary.json:listener_count_after_stop" in errors
    assert "invalid_report_result:final_result" in errors


def test_sensitive_path_address_and_secret_like_text_are_rejected(tmp_path: Path) -> None:
    validator = _validator()
    _write_valid_evidence(validator, tmp_path)
    path = tmp_path / "api-capability-map.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["unsafe"] = [
        "C:" + "\\Users" + "\\local\\fixture",
        "proxy at " + "0xDEADBEEF",
        "A" * 64,
    ]
    path.write_text(json.dumps(payload), encoding="utf-8")

    findings = validator.validate_evidence(tmp_path)
    assert "sanitation:api-capability-map.json:local_path" in findings
    assert "sanitation:api-capability-map.json:memory_address" in findings
    assert "sanitation:api-capability-map.json:hex_secret" in findings
    assert "sanitation:api-capability-map.json:long_secret_like" in findings


def test_opaque_protocol_ids_do_not_mask_real_address_like_text(tmp_path: Path) -> None:
    validator = _validator()
    path = tmp_path / "evidence.json"
    path.write_text(
        json.dumps(
            {
                "document_id": "doc_00xA000000000000000000",
                "snapshot_id": "snap_00xB000000000000000000",
                "identity_session_id": "ids_00xC000000000000000000",
                "object_id": "obj_00xD000000000000000000",
            }
        ),
        encoding="utf-8",
    )

    assert validator._scan_sensitive_artifacts(tmp_path) == []

    path.write_text(
        json.dumps(
            {
                "object_id": "obj_00xD000000000000000000",
                "unsafe_label": "proxy at " + "0xDEADBEEF",
            }
        ),
        encoding="utf-8",
    )

    assert validator._scan_sensitive_artifacts(tmp_path) == [
        "sanitation:evidence.json:memory_address"
    ]

    path.write_text(
        json.dumps(
            {
                "not_an_opaque_id": "obj_" + "Z" * 64,
            }
        ),
        encoding="utf-8",
    )

    assert validator._scan_sensitive_artifacts(tmp_path) == [
        "sanitation:evidence.json:long_secret_like"
    ]


def test_unknown_fields_at_every_graph_wire_level_are_rejected(tmp_path: Path) -> None:
    validator = _validator()
    _write_valid_evidence(validator, tmp_path)
    mutations = {
        "empty-document.json": lambda payload: payload["response"].update({"unknown": 1}),
        "isolated-objects.json": lambda payload: payload["response"]["result"].update(
            {"unknown": 1}
        ),
        "partdesign-chain.json": lambda payload: payload["response"]["result"]["nodes"][0].update(
            {"unknown": 1}
        ),
        "one-edge.json": lambda payload: payload["response"]["result"]["edges"][0].update(
            {"unknown": 1}
        ),
        "group-container.json": lambda payload: payload["response"]["result"]["page"].update(
            {"unknown": 1}
        ),
        "app-link.json": lambda payload: payload["response"]["result"]["truncation"].update(
            {"unknown": 1}
        ),
    }
    for filename, mutate in mutations.items():
        path = tmp_path / filename
        payload = json.loads(path.read_text(encoding="utf-8"))
        mutate(payload)
        path.write_text(json.dumps(payload), encoding="utf-8")

    errors = validator.validate_evidence(tmp_path)

    for filename in mutations:
        assert f"invalid_schema:{filename}:response" in errors


def test_false_relation_fingerprint_and_trivial_bounds_are_rejected(tmp_path: Path) -> None:
    validator = _validator()
    _write_valid_evidence(validator, tmp_path)
    graph_path = tmp_path / "one-edge.json"
    graph = json.loads(graph_path.read_text(encoding="utf-8"))
    graph["capture"]["known_direct_relations"] = []
    graph_path.write_text(json.dumps(graph), encoding="utf-8")

    bounds_path = tmp_path / "bounds-summary.json"
    bounds = json.loads(bounds_path.read_text(encoding="utf-8"))
    bounds["high_node"]["total_object_count"] = 1
    bounds["high_node"]["returned_node_count"] = 1
    bounds["high_edge"]["known_edge_count"] = 1
    bounds["high_edge"]["returned_edge_count"] = 1
    bounds["high_edge"]["omitted_edge_count"] = 0
    bounds["high_edge"]["known_direct_relations"] = bounds["high_edge"]["known_direct_relations"][
        :-1
    ]
    bounds["byte_boundary"]["next_candidate_response"] = bounds["byte_boundary"][
        "accepted_response"
    ]
    bounds["byte_boundary"]["next_line_bytes_including_newline"] = 65_537
    bounds_path.write_text(json.dumps(bounds), encoding="utf-8")

    errors = validator.validate_evidence(tmp_path)

    assert "invalid_relation:one-edge.json:captured_edge_fingerprint" in errors
    assert "invalid_relation:bounds-summary.json:high_node_counts" in errors
    assert "invalid_relation:bounds-summary.json:high_edge_counts" in errors
    assert "invalid_relation:bounds-summary.json:high_edge.known_direct_relations" in errors
    assert "invalid_relation:bounds-summary.json:byte_boundary.bytes" in errors
    assert "invalid_relation:bounds-summary.json:byte_boundary.adjacency" in errors


def test_all_windows_drive_paths_are_rejected_but_safe_colons_are_allowed(
    tmp_path: Path,
) -> None:
    validator = _validator()
    _write_valid_evidence(validator, tmp_path)
    path = tmp_path / "api-capability-map.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["path_samples"] = [
        "C:/private/fixture.FCStd",
        "F:" + "\\private\\fixture.FCStd",
        "G:/workspace/fixture.FCStd",
        "ratio: value",
    ]
    path.write_text(json.dumps(payload), encoding="utf-8")

    findings = validator.validate_evidence(tmp_path)

    assert findings.count("sanitation:api-capability-map.json:local_path") == 1
