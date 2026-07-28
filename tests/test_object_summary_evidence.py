from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any

DOC_ID = "doc_A123456789012345678901"
SNAP_ID = "snap_B123456789012345678901"
NEXT_SNAP_ID = "snap_C123456789012345678901"
IDS_ID = "ids_D123456789012345678901"
NEXT_IDS_ID = "ids_E123456789012345678901"
OBJ_ID = "obj_F123456789012345678901"
NEXT_OBJ_ID = "obj_G123456789012345678901"


def _validator() -> Any:
    path = Path("scripts/validate_object_summary_evidence.py").resolve()
    spec = importlib.util.spec_from_file_location("object_summary_evidence", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _observations() -> dict[str, Any]:
    return {
        "active_document": "active-fixture",
        "open_documents": ["Fixture"],
        "document_name": "Fixture",
        "document_label": "Fixture",
        "object_count": 3,
        "native_membership_order": ["Box", "Cylinder", "Sphere"],
        "object_scalars": "sanitized-fingerprint",
        "visibility": [True, False, True],
        "modified_state": False,
        "gui_selection": [],
        "active_workbench": "OpenCADBridgeWorkbench",
        "recompute_state": "not_observable",
        "undo_transaction_state": "not_observable",
    }


def _base(fixture: str) -> dict[str, Any]:
    return {
        "fixture": fixture,
        "operation": "document.list_objects",
        "protocol_version": "0.1",
        "freecad_version": "1.1.1",
        "status": "pass",
    }


def _valid_payload(fixture: str) -> dict[str, Any]:
    payload = _base(fixture)
    fixture_fields: dict[str, dict[str, Any]] = {
        "environment": {
            "freecad_python_version": "3.11.14",
            "occt_version": "7.8.1",
            "pyside_version": "6.8.3",
            "qt_version": "6.8.3",
            "operating_system": "Windows 11",
            "architecture": "x86_64",
            "staged_addon_hashes_match": True,
            "commands_registered": True,
            "listener_count": 1,
            "report_view_traceback": False,
        },
        "no_active_document": {
            "error": {"code": "NO_ACTIVE_DOCUMENT", "retryable": True},
            "result_is_null": True,
            "response_schema_valid": True,
        },
        "empty_document": {
            "document_id": DOC_ID,
            "snapshot_id": SNAP_ID,
            "identity_session_id": IDS_ID,
            "total_object_count": 0,
            "returned_count": 0,
            "truncated": False,
            "native_order_pass": True,
            "response_schema_valid": True,
        },
        "one_object": {
            "document_id": DOC_ID,
            "snapshot_id": SNAP_ID,
            "identity_session_id": IDS_ID,
            "total_object_count": 1,
            "returned_count": 1,
            "object_id": OBJ_ID,
            "nested_honesty_fields_pass": True,
            "native_order_pass": True,
            "response_schema_valid": True,
        },
        "heterogeneous_objects": {
            "document_id": DOC_ID,
            "snapshot_id": SNAP_ID,
            "identity_session_id": IDS_ID,
            "total_object_count": 3,
            "returned_count": 3,
            "native_order_pass": True,
            "scalar_fields_pass": True,
            "nested_honesty_fields_pass": True,
            "response_schema_valid": True,
        },
        "label_rename": {
            "before": {"object_id": OBJ_ID, "snapshot_id": SNAP_ID},
            "after": {"object_id": OBJ_ID, "snapshot_id": NEXT_SNAP_ID},
            "label_changed": True,
        },
        "delete_recreate": {
            "deleted_object_id": OBJ_ID,
            "recreated_object_id": NEXT_OBJ_ID,
            "old_id_reappeared": False,
            "lifecycle_epoch_changed": True,
        },
        "repeated_100": {
            "request_count": 100,
            "success_count": 100,
            "unique_snapshot_count": 100,
            "stable_document_id": True,
            "stable_object_ids": True,
            "request_correlation_pass": True,
        },
        "concurrent_burst": {
            "request_count": 8,
            "success_count": 8,
            "unique_snapshot_count": 8,
            "stable_document_id": True,
            "stable_object_ids": True,
            "request_correlation_pass": True,
            "deadlock_detected": False,
        },
        "active_switch_between_capture_phases": {
            "result_kind": "sanitized_failure",
            "bounded_attempt_count": 2,
            "mixed_document_data": False,
            "late_success": False,
        },
        "restart_identity": {
            "before": {
                "identity_session_id": IDS_ID,
                "document_id": DOC_ID,
                "object_id": OBJ_ID,
            },
            "after": {
                "identity_session_id": NEXT_IDS_ID,
                "document_id": "doc_H123456789012345678901",
                "object_id": NEXT_OBJ_ID,
            },
            "coordinator_changed": True,
            "observer_changed": True,
            "dispatcher_changed": True,
            "server_changed": True,
            "old_generation_result_delivered": False,
        },
        "response_size_boundary": {
            "maximum_line_bytes_including_newline": 65_536,
            "all_lines_within_limit": True,
            "largest_fitting_prefix_pass": True,
            "one_byte_over_rejected": True,
            "single_write_pass": True,
            "real_prefix": {
                "total_object_count": 500,
                "returned_prefix_count": 160,
                "omitted_object_count": 340,
                "truncated": True,
                "object_limit_reached": True,
                "accepted_line_bytes_including_newline": 65_000,
                "next_prefix_line_bytes_including_newline": 65_700,
            },
            "writer_probe": {
                "exact_limit_line_bytes": 65_536,
                "exact_limit_write_count": 1,
                "one_byte_over_line_bytes": 65_537,
                "one_byte_over_write_count": 0,
            },
        },
        "high_count_latency": {
            "request_deadline_seconds": 2.0,
            "heartbeat_interval_ms": 50,
            "elapsed_seconds_500": 0.5,
            "elapsed_seconds_501": 0.6,
            "maximum_heartbeat_gap_ms": 100,
            "heartbeat_sample_count": 6,
            "heartbeat_500": {
                "gap_samples_ms": [50, 100, 50],
                "sample_count": 3,
                "maximum_gap_ms": 100,
            },
            "heartbeat_501": {
                "gap_samples_ms": [50, 75, 50],
                "sample_count": 3,
                "maximum_gap_ms": 75,
            },
            "objects_acquisitions_per_attempt": 2,
            "gui_responsive": True,
            "report_view_traceback": False,
            "total_object_count_500": 500,
            "total_object_count_501": 501,
            "returned_count_500": 160,
            "returned_count_501": 160,
            "omitted_count_500": 340,
            "omitted_count_501": 341,
            "truncated_500": True,
            "truncated_501": True,
            "response_line_bytes_500": 65_000,
            "response_line_bytes_501": 65_010,
        },
        "observer_callbacks": {
            "binding_attached": True,
            "document_lifecycle_available": True,
            "object_lifecycle_available": True,
            "create_callback_on_gui_thread": True,
            "label_change_preserved_object_id": True,
            "name_change_rotated_or_failed_closed": True,
            "delete_invalidated_old_id": True,
            "delete_recreate_new_epoch_and_id": True,
            "document_close_invalidated_objects": True,
            "stop_detached_binding": True,
            "post_detach_isolated_from_new_generation": True,
            "callback_order_unambiguous": True,
        },
        "non_mutation_before": {
            "comparison_id": "comparison-1",
            "observations": _observations(),
            "forbidden_getter_calls": 0,
            "fixture_setup_complete": True,
        },
        "non_mutation_after": {
            "comparison_id": "comparison-1",
            "observations": _observations(),
            "forbidden_getter_calls": 0,
            "mutation_detected": False,
            "all_observable_unchanged": True,
            "observable_differences": [],
        },
    }
    payload.update(fixture_fields[fixture])
    return payload


def _valid_report() -> str:
    return "\n".join(
        (
            "## Observation API map",
            "Recorded.",
            "## Before and after comparison",
            "Recorded.",
            "## Unsupported observations",
            "Recorded.",
            "## Evidence scan",
            "Evidence scan command: rg <approved-context-aware-patterns>",
            "Evidence scan result: PASS",
            "Listener cleanup: PASS",
            "Observer detach: PASS",
            "Report View traceback: NONE",
            "## Final result",
            "Final result: PASS",
        )
    )


def _write_valid_evidence(validator: Any, root: Path) -> None:
    for filename, fixture in validator.REQUIRED_JSON_FIXTURES.items():
        (root / filename).write_text(
            json.dumps(_valid_payload(fixture)),
            encoding="utf-8",
        )
    (root / validator.REQUIRED_REPORT).write_text(
        _valid_report(),
        encoding="utf-8",
    )


def test_checked_in_real_evidence_passes_freeze() -> None:
    validator = _validator()
    evidence_dir = Path("tests/evidence/object-summary-inspection")

    assert validator.validate_evidence(evidence_dir) == []


def test_prepared_pending_evidence_is_complete_but_blocks_freeze(
    tmp_path: Path,
) -> None:
    validator = _validator()
    for filename, fixture in validator.REQUIRED_JSON_FIXTURES.items():
        payload = _valid_payload(fixture)
        payload["status"] = validator.PENDING_MARKER
        (tmp_path / filename).write_text(json.dumps(payload), encoding="utf-8")
    (tmp_path / validator.REQUIRED_REPORT).write_text(
        validator.PENDING_MARKER,
        encoding="utf-8",
    )

    assert validator.validate_evidence(tmp_path, allow_pending=True) == []
    freeze_errors = validator.validate_evidence(tmp_path)
    assert freeze_errors
    assert all(error.startswith("pending:") for error in freeze_errors)


def test_fixture_specific_complete_evidence_passes_freeze(tmp_path: Path) -> None:
    validator = _validator()
    _write_valid_evidence(validator, tmp_path)

    assert validator.validate_evidence(tmp_path) == []


def test_only_approved_race_with_barrier_proof_may_be_not_reproduced(
    tmp_path: Path,
) -> None:
    validator = _validator()
    _write_valid_evidence(validator, tmp_path)
    filename = "active-switch-summary.json"
    payload = _base("active_switch_between_capture_phases")
    payload.update(
        {
            "status": "not_reproduced",
            "race": {
                "attempted": True,
                "deterministic_fake_barrier_pass": True,
                "reason_code": "race_not_reproduced",
                "attempt_count": 10,
                "mixed_document_data": False,
                "late_success": False,
            },
        }
    )
    (tmp_path / filename).write_text(json.dumps(payload), encoding="utf-8")

    assert validator.validate_evidence(tmp_path) == []

    payload["race"].pop("deterministic_fake_barrier_pass")
    (tmp_path / filename).write_text(json.dumps(payload), encoding="utf-8")
    assert (
        f"missing_field:{filename}:race.deterministic_fake_barrier_pass"
        in validator.validate_evidence(tmp_path)
    )

    disallowed = _valid_payload("one_object")
    disallowed["status"] = "not_reproduced"
    disallowed["race"] = {
        "attempted": True,
        "deterministic_fake_barrier_pass": True,
        "reason_code": "race_not_reproduced",
        "attempt_count": 1,
        "mixed_document_data": False,
        "late_success": False,
    }
    (tmp_path / "one-object.json").write_text(
        json.dumps(disallowed),
        encoding="utf-8",
    )
    assert "not_reproduced:one-object.json" in validator.validate_evidence(tmp_path)


def test_missing_measurements_and_wrong_runtime_values_block_freeze(
    tmp_path: Path,
) -> None:
    validator = _validator()
    _write_valid_evidence(validator, tmp_path)

    latency = _valid_payload("high_count_latency")
    latency.pop("maximum_heartbeat_gap_ms")
    (tmp_path / "high-count-latency.json").write_text(
        json.dumps(latency),
        encoding="utf-8",
    )
    assert (
        "missing_field:high-count-latency.json:maximum_heartbeat_gap_ms"
        in validator.validate_evidence(tmp_path)
    )

    environment = _valid_payload("environment")
    environment["freecad_version"] = None
    environment["protocol_version"] = "9.9"
    (tmp_path / "environment.json").write_text(
        json.dumps(environment),
        encoding="utf-8",
    )
    errors = validator.validate_evidence(tmp_path)
    assert "invalid_field:environment.json:freecad_version" in errors
    assert "invalid_field:environment.json:protocol_version" in errors

    _write_valid_evidence(validator, tmp_path)
    environment = _valid_payload("environment")
    environment["freecad_python_version"] = "3.12.0"
    environment["operating_system"] = "Linux"
    (tmp_path / "environment.json").write_text(
        json.dumps(environment),
        encoding="utf-8",
    )
    errors = validator.validate_evidence(tmp_path)
    assert "invalid_field:environment.json:freecad_python_version" in errors
    assert "invalid_field:environment.json:operating_system" in errors


def test_runtime_measurements_must_be_recomputable(tmp_path: Path) -> None:
    validator = _validator()
    _write_valid_evidence(validator, tmp_path)

    latency = _valid_payload("high_count_latency")
    latency["heartbeat_500"]["maximum_gap_ms"] = 99
    latency["omitted_count_501"] = 340
    (tmp_path / "high-count-latency.json").write_text(
        json.dumps(latency),
        encoding="utf-8",
    )
    errors = validator.validate_evidence(tmp_path)
    assert "invalid_relation:high-count-latency.json:heartbeat_500_maximum_gap" in errors
    assert "invalid_relation:high-count-latency.json:object_counts_501" in errors

    boundary = _valid_payload("response_size_boundary")
    boundary["real_prefix"]["omitted_object_count"] = 339
    boundary["writer_probe"]["exact_limit_write_count"] = 2
    (tmp_path / "response-size-boundary.json").write_text(
        json.dumps(boundary),
        encoding="utf-8",
    )
    errors = validator.validate_evidence(tmp_path)
    assert "invalid_relation:response-size-boundary.json:real_prefix_counts" in errors
    assert (
        "invalid_field:response-size-boundary.json:writer_probe.exact_limit_write_count" in errors
    )


def test_failed_misassigned_and_cross_file_evidence_cannot_pass(
    tmp_path: Path,
) -> None:
    validator = _validator()
    _write_valid_evidence(validator, tmp_path)

    failed = _valid_payload("one_object")
    failed["status"] = "FAIL"
    failed["fixture"] = "active_switch_between_capture_phases"
    (tmp_path / "one-object.json").write_text(json.dumps(failed), encoding="utf-8")
    errors = validator.validate_evidence(tmp_path)
    assert "invalid_status:one-object.json" in errors
    assert "fixture_mismatch:one-object.json" in errors

    before = _valid_payload("non_mutation_before")
    before["comparison_id"] = "different-comparison"
    (tmp_path / "non-mutation-before.json").write_text(
        json.dumps(before),
        encoding="utf-8",
    )
    assert "comparison_mismatch:non-mutation-before-after" in validator.validate_evidence(tmp_path)

    _write_valid_evidence(validator, tmp_path)
    after = _valid_payload("non_mutation_after")
    after["observations"]["object_count"] = 4
    (tmp_path / "non-mutation-after.json").write_text(
        json.dumps(after),
        encoding="utf-8",
    )
    assert "observation_mismatch:non-mutation-before-after" in validator.validate_evidence(tmp_path)


def test_manual_fail_or_missing_scan_cannot_pass_freeze(tmp_path: Path) -> None:
    validator = _validator()
    _write_valid_evidence(validator, tmp_path)
    report_path = tmp_path / validator.REQUIRED_REPORT
    report_path.write_text(
        _valid_report().replace("Final result: PASS", "Final result: FAIL"),
        encoding="utf-8",
    )
    assert "invalid_report_result:final_result" in validator.validate_evidence(tmp_path)

    report_path.write_text(
        _valid_report().replace(
            "Evidence scan result: PASS",
            "Evidence scan result: FAIL",
        ),
        encoding="utf-8",
    )
    assert "invalid_report_result:evidence_scan_result" in validator.validate_evidence(tmp_path)


def test_manual_contradictions_and_duplicate_passes_cannot_pass_freeze(
    tmp_path: Path,
) -> None:
    validator = _validator()
    _write_valid_evidence(validator, tmp_path)
    report_path = tmp_path / validator.REQUIRED_REPORT

    report_path.write_text(
        _valid_report() + "\nFinal result: FAIL\n",
        encoding="utf-8",
    )
    assert "invalid_report_result:final_result" in validator.validate_evidence(tmp_path)

    report_path.write_text(
        _valid_report() + "\nFinal result: PASS\n",
        encoding="utf-8",
    )
    assert "invalid_report_result:final_result" in validator.validate_evidence(tmp_path)

    report_path.write_text(
        _valid_report() + "\nListener cleanup: FAIL\n",
        encoding="utf-8",
    )
    assert "invalid_report_result:listener_cleanup" in validator.validate_evidence(tmp_path)
