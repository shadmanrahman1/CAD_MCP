"""Validate 006D real-FreeCAD evidence completeness before milestone freeze."""

from __future__ import annotations

import argparse
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EVIDENCE_DIR = REPO_ROOT / "tests" / "evidence" / "object-summary-inspection"
PENDING_MARKER = "PENDING_REAL_FREECAD_EVIDENCE"
REQUIRED_JSON_FIXTURES = {
    "environment.json": "environment",
    "no-active-document.json": "no_active_document",
    "empty-document.json": "empty_document",
    "one-object.json": "one_object",
    "heterogeneous-objects.json": "heterogeneous_objects",
    "label-rename.json": "label_rename",
    "delete-recreate.json": "delete_recreate",
    "repeated-100-summary.json": "repeated_100",
    "concurrent-burst-summary.json": "concurrent_burst",
    "active-switch-summary.json": "active_switch_between_capture_phases",
    "restart-identity-summary.json": "restart_identity",
    "response-size-boundary.json": "response_size_boundary",
    "high-count-latency.json": "high_count_latency",
    "observer-callback-summary.json": "observer_callbacks",
    "non-mutation-before.json": "non_mutation_before",
    "non-mutation-after.json": "non_mutation_after",
}
REQUIRED_JSON_FILES = tuple(REQUIRED_JSON_FIXTURES)
REQUIRED_REPORT = "manual-test-report.md"
ALLOWED_NOT_REPRODUCED_FIXTURES = {
    "active_switch_between_capture_phases",
    "object_deletion_during_capture",
    "timeout_at_prepared_commit",
}
REQUIRED_REAL_FIELDS = {
    "fixture",
    "operation",
    "protocol_version",
    "freecad_version",
    "status",
}
SUPPORTED_PROTOCOL_VERSION = "0.1"
SUPPORTED_FREECAD_VERSION = "1.1.1"
SUPPORTED_FREECAD_PYTHON_VERSION = "3.11.14"
SUPPORTED_OCCT_VERSION = "7.8.1"
SUPPORTED_PYSIDE_VERSION = "6.8.3"
SUPPORTED_QT_VERSION = "6.8.3"
SUPPORTED_OPERATION = "document.list_objects"
SUPPORTED_ARCHITECTURE = "x86_64"
SUPPORTED_OS_PREFIXES = ("Microsoft Windows 11", "Windows 11")
REQUEST_DEADLINE_SECONDS = 2.0
HEARTBEAT_INTERVAL_MS = 50
MAX_HEARTBEAT_GAP_MS = 500
MAX_RESPONSE_BYTES = 65_536
DOCUMENT_ID_PATTERN = re.compile(r"doc_[A-Za-z0-9_-]{22}")
SNAPSHOT_ID_PATTERN = re.compile(r"snap_[A-Za-z0-9_-]{22}")
IDENTITY_ID_PATTERN = re.compile(r"ids_[A-Za-z0-9_-]{22}")
OBJECT_ID_PATTERN = re.compile(r"obj_[A-Za-z0-9_-]{22}")
NON_MUTATION_OBSERVATIONS = {
    "active_document",
    "open_documents",
    "document_name",
    "document_label",
    "object_count",
    "native_membership_order",
    "object_scalars",
    "visibility",
    "modified_state",
    "gui_selection",
    "active_workbench",
    "recompute_state",
    "undo_transaction_state",
}
_MISSING = object()


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _is_nonempty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _matches(pattern: re.Pattern[str]) -> Callable[[Any], bool]:
    return lambda value: isinstance(value, str) and pattern.fullmatch(value) is not None


def _equals(expected: Any) -> Callable[[Any], bool]:
    return lambda value: value == expected and type(value) is type(expected)


def _value_at(payload: dict[str, Any], path: str) -> Any:
    value: Any = payload
    for component in path.split("."):
        if not isinstance(value, dict) or component not in value:
            return _MISSING
        value = value[component]
    return value


def _require(
    errors: list[str],
    filename: str,
    payload: dict[str, Any],
    path: str,
    predicate: Callable[[Any], bool],
) -> None:
    value = _value_at(payload, path)
    if value is _MISSING:
        errors.append(f"missing_field:{filename}:{path}")
    elif not predicate(value):
        errors.append(f"invalid_field:{filename}:{path}")


def _validate_common_runtime_fields(
    errors: list[str],
    filename: str,
    payload: dict[str, Any],
) -> None:
    _require(errors, filename, payload, "operation", _equals(SUPPORTED_OPERATION))
    _require(
        errors,
        filename,
        payload,
        "protocol_version",
        _equals(SUPPORTED_PROTOCOL_VERSION),
    )
    _require(
        errors,
        filename,
        payload,
        "freecad_version",
        _equals(SUPPORTED_FREECAD_VERSION),
    )


def _validate_identity_triplet(
    errors: list[str],
    filename: str,
    payload: dict[str, Any],
    prefix: str = "",
) -> None:
    path_prefix = f"{prefix}." if prefix else ""
    _require(
        errors,
        filename,
        payload,
        f"{path_prefix}document_id",
        _matches(DOCUMENT_ID_PATTERN),
    )
    _require(
        errors,
        filename,
        payload,
        f"{path_prefix}snapshot_id",
        _matches(SNAPSHOT_ID_PATTERN),
    )
    _require(
        errors,
        filename,
        payload,
        f"{path_prefix}identity_session_id",
        _matches(IDENTITY_ID_PATTERN),
    )


def _validate_heartbeat_measurement(
    errors: list[str],
    filename: str,
    payload: dict[str, Any],
    prefix: str,
) -> None:
    samples_path = f"{prefix}.gap_samples_ms"
    count_path = f"{prefix}.sample_count"
    maximum_path = f"{prefix}.maximum_gap_ms"
    _require(
        errors,
        filename,
        payload,
        samples_path,
        lambda value: isinstance(value, list)
        and bool(value)
        and all(_is_number(item) and item >= 0 for item in value),
    )
    _require(
        errors,
        filename,
        payload,
        count_path,
        lambda value: _is_int(value) and value > 0,
    )
    _require(
        errors,
        filename,
        payload,
        maximum_path,
        lambda value: _is_number(value) and 0 <= value <= MAX_HEARTBEAT_GAP_MS,
    )
    samples = _value_at(payload, samples_path)
    count = _value_at(payload, count_path)
    maximum = _value_at(payload, maximum_path)
    if isinstance(samples, list) and _is_int(count) and len(samples) != count:
        errors.append(f"invalid_relation:{filename}:{prefix}_sample_count")
    if (
        isinstance(samples, list)
        and samples
        and all(_is_number(item) for item in samples)
        and _is_number(maximum)
        and max(samples) != maximum
    ):
        errors.append(f"invalid_relation:{filename}:{prefix}_maximum_gap")


def _validate_pass_fixture(
    errors: list[str],
    filename: str,
    fixture: str,
    payload: dict[str, Any],
) -> None:
    true = _equals(True)
    false = _equals(False)

    def positive_int(value: Any) -> bool:
        return _is_int(value) and value > 0

    if fixture == "environment":
        for field, expected in (
            ("freecad_python_version", SUPPORTED_FREECAD_PYTHON_VERSION),
            ("occt_version", SUPPORTED_OCCT_VERSION),
            ("pyside_version", SUPPORTED_PYSIDE_VERSION),
            ("qt_version", SUPPORTED_QT_VERSION),
        ):
            _require(errors, filename, payload, field, _equals(expected))
        _require(
            errors,
            filename,
            payload,
            "operating_system",
            lambda value: isinstance(value, str) and value.startswith(SUPPORTED_OS_PREFIXES),
        )
        _require(
            errors,
            filename,
            payload,
            "architecture",
            _equals(SUPPORTED_ARCHITECTURE),
        )
        _require(errors, filename, payload, "staged_addon_hashes_match", true)
        _require(errors, filename, payload, "commands_registered", true)
        _require(errors, filename, payload, "listener_count", _equals(1))
        _require(errors, filename, payload, "report_view_traceback", false)
        return

    if fixture == "no_active_document":
        _require(
            errors,
            filename,
            payload,
            "error.code",
            _equals("NO_ACTIVE_DOCUMENT"),
        )
        _require(errors, filename, payload, "error.retryable", true)
        _require(errors, filename, payload, "result_is_null", true)
        _require(errors, filename, payload, "response_schema_valid", true)
        return

    if fixture == "empty_document":
        _validate_identity_triplet(errors, filename, payload)
        _require(errors, filename, payload, "total_object_count", _equals(0))
        _require(errors, filename, payload, "returned_count", _equals(0))
        _require(errors, filename, payload, "truncated", false)
        _require(errors, filename, payload, "native_order_pass", true)
        _require(errors, filename, payload, "response_schema_valid", true)
        return

    if fixture == "one_object":
        _validate_identity_triplet(errors, filename, payload)
        _require(errors, filename, payload, "total_object_count", _equals(1))
        _require(errors, filename, payload, "returned_count", _equals(1))
        _require(errors, filename, payload, "object_id", _matches(OBJECT_ID_PATTERN))
        _require(errors, filename, payload, "nested_honesty_fields_pass", true)
        _require(errors, filename, payload, "native_order_pass", true)
        _require(errors, filename, payload, "response_schema_valid", true)
        return

    if fixture == "heterogeneous_objects":
        _validate_identity_triplet(errors, filename, payload)
        _require(errors, filename, payload, "total_object_count", positive_int)
        _require(errors, filename, payload, "returned_count", positive_int)
        _require(errors, filename, payload, "native_order_pass", true)
        _require(errors, filename, payload, "scalar_fields_pass", true)
        _require(errors, filename, payload, "nested_honesty_fields_pass", true)
        _require(errors, filename, payload, "response_schema_valid", true)
        total = _value_at(payload, "total_object_count")
        returned = _value_at(payload, "returned_count")
        if _is_int(total) and _is_int(returned) and returned > total:
            errors.append(f"invalid_relation:{filename}:returned_count")
        return

    if fixture == "label_rename":
        for path in ("before.object_id", "after.object_id"):
            _require(errors, filename, payload, path, _matches(OBJECT_ID_PATTERN))
        for path in ("before.snapshot_id", "after.snapshot_id"):
            _require(errors, filename, payload, path, _matches(SNAPSHOT_ID_PATTERN))
        _require(errors, filename, payload, "label_changed", true)
        if _value_at(payload, "before.object_id") != _value_at(payload, "after.object_id"):
            errors.append(f"invalid_relation:{filename}:object_id_changed")
        if _value_at(payload, "before.snapshot_id") == _value_at(payload, "after.snapshot_id"):
            errors.append(f"invalid_relation:{filename}:snapshot_id_not_fresh")
        return

    if fixture == "delete_recreate":
        for path in ("deleted_object_id", "recreated_object_id"):
            _require(errors, filename, payload, path, _matches(OBJECT_ID_PATTERN))
        _require(errors, filename, payload, "old_id_reappeared", false)
        _require(errors, filename, payload, "lifecycle_epoch_changed", true)
        if _value_at(payload, "deleted_object_id") == _value_at(payload, "recreated_object_id"):
            errors.append(f"invalid_relation:{filename}:object_id_reused")
        return

    if fixture == "repeated_100":
        _require(errors, filename, payload, "request_count", _equals(100))
        _require(errors, filename, payload, "success_count", _equals(100))
        _require(errors, filename, payload, "unique_snapshot_count", _equals(100))
        _require(errors, filename, payload, "stable_document_id", true)
        _require(errors, filename, payload, "stable_object_ids", true)
        _require(errors, filename, payload, "request_correlation_pass", true)
        return

    if fixture == "concurrent_burst":
        for path in ("request_count", "success_count", "unique_snapshot_count"):
            _require(errors, filename, payload, path, positive_int)
        _require(errors, filename, payload, "stable_document_id", true)
        _require(errors, filename, payload, "stable_object_ids", true)
        _require(errors, filename, payload, "request_correlation_pass", true)
        _require(errors, filename, payload, "deadlock_detected", false)
        request_count = _value_at(payload, "request_count")
        success_count = _value_at(payload, "success_count")
        snapshot_count = _value_at(payload, "unique_snapshot_count")
        if (
            _is_int(request_count)
            and _is_int(success_count)
            and _is_int(snapshot_count)
            and (success_count != request_count or snapshot_count != request_count)
        ):
            errors.append(f"invalid_relation:{filename}:burst_counts")
        return

    if fixture == "active_switch_between_capture_phases":
        _require(
            errors,
            filename,
            payload,
            "result_kind",
            lambda value: value in {"stable_success", "sanitized_failure"},
        )
        _require(
            errors,
            filename,
            payload,
            "bounded_attempt_count",
            lambda value: _is_int(value) and 1 <= value <= 2,
        )
        _require(errors, filename, payload, "mixed_document_data", false)
        _require(errors, filename, payload, "late_success", false)
        return

    if fixture == "restart_identity":
        for path, pattern in (
            ("before.identity_session_id", IDENTITY_ID_PATTERN),
            ("after.identity_session_id", IDENTITY_ID_PATTERN),
            ("before.document_id", DOCUMENT_ID_PATTERN),
            ("after.document_id", DOCUMENT_ID_PATTERN),
            ("before.object_id", OBJECT_ID_PATTERN),
            ("after.object_id", OBJECT_ID_PATTERN),
        ):
            _require(errors, filename, payload, path, _matches(pattern))
        for field in (
            "coordinator_changed",
            "observer_changed",
            "dispatcher_changed",
            "server_changed",
        ):
            _require(errors, filename, payload, field, true)
        _require(errors, filename, payload, "old_generation_result_delivered", false)
        for field in ("identity_session_id", "document_id", "object_id"):
            if _value_at(payload, f"before.{field}") == _value_at(payload, f"after.{field}"):
                errors.append(f"invalid_relation:{filename}:{field}_not_fresh")
        return

    if fixture == "response_size_boundary":
        _require(
            errors,
            filename,
            payload,
            "maximum_line_bytes_including_newline",
            lambda value: _is_int(value) and 0 < value <= MAX_RESPONSE_BYTES,
        )
        _require(errors, filename, payload, "all_lines_within_limit", true)
        _require(errors, filename, payload, "largest_fitting_prefix_pass", true)
        _require(errors, filename, payload, "one_byte_over_rejected", true)
        _require(errors, filename, payload, "single_write_pass", true)
        _require(
            errors,
            filename,
            payload,
            "real_prefix.total_object_count",
            _equals(500),
        )
        _require(
            errors,
            filename,
            payload,
            "real_prefix.returned_prefix_count",
            lambda value: _is_int(value) and 0 < value <= 500,
        )
        _require(
            errors,
            filename,
            payload,
            "real_prefix.omitted_object_count",
            lambda value: _is_int(value) and value > 0,
        )
        _require(errors, filename, payload, "real_prefix.truncated", true)
        _require(errors, filename, payload, "real_prefix.object_limit_reached", true)
        _require(
            errors,
            filename,
            payload,
            "real_prefix.accepted_line_bytes_including_newline",
            lambda value: _is_int(value) and 0 < value <= MAX_RESPONSE_BYTES,
        )
        _require(
            errors,
            filename,
            payload,
            "real_prefix.next_prefix_line_bytes_including_newline",
            lambda value: _is_int(value) and value > MAX_RESPONSE_BYTES,
        )
        _require(
            errors,
            filename,
            payload,
            "writer_probe.exact_limit_line_bytes",
            _equals(MAX_RESPONSE_BYTES),
        )
        _require(
            errors,
            filename,
            payload,
            "writer_probe.exact_limit_write_count",
            _equals(1),
        )
        _require(
            errors,
            filename,
            payload,
            "writer_probe.one_byte_over_line_bytes",
            _equals(MAX_RESPONSE_BYTES + 1),
        )
        _require(
            errors,
            filename,
            payload,
            "writer_probe.one_byte_over_write_count",
            _equals(0),
        )
        total = _value_at(payload, "real_prefix.total_object_count")
        returned = _value_at(payload, "real_prefix.returned_prefix_count")
        omitted = _value_at(payload, "real_prefix.omitted_object_count")
        accepted = _value_at(
            payload,
            "real_prefix.accepted_line_bytes_including_newline",
        )
        exact = _value_at(payload, "writer_probe.exact_limit_line_bytes")
        maximum = _value_at(payload, "maximum_line_bytes_including_newline")
        if (
            _is_int(total)
            and _is_int(returned)
            and _is_int(omitted)
            and total - returned != omitted
        ):
            errors.append(f"invalid_relation:{filename}:real_prefix_counts")
        if (
            _is_int(accepted)
            and _is_int(exact)
            and _is_int(maximum)
            and max(accepted, exact) != maximum
        ):
            errors.append(f"invalid_relation:{filename}:maximum_line_bytes")
        return

    if fixture == "high_count_latency":
        _require(
            errors,
            filename,
            payload,
            "request_deadline_seconds",
            _equals(REQUEST_DEADLINE_SECONDS),
        )
        _require(
            errors,
            filename,
            payload,
            "heartbeat_interval_ms",
            _equals(HEARTBEAT_INTERVAL_MS),
        )
        for path in ("elapsed_seconds_500", "elapsed_seconds_501"):
            _require(
                errors,
                filename,
                payload,
                path,
                lambda value: _is_number(value) and 0 <= value < REQUEST_DEADLINE_SECONDS,
            )
        _require(
            errors,
            filename,
            payload,
            "maximum_heartbeat_gap_ms",
            lambda value: _is_number(value) and 0 <= value <= MAX_HEARTBEAT_GAP_MS,
        )
        _require(errors, filename, payload, "heartbeat_sample_count", positive_int)
        _require(errors, filename, payload, "objects_acquisitions_per_attempt", _equals(2))
        _require(errors, filename, payload, "gui_responsive", true)
        _require(errors, filename, payload, "report_view_traceback", false)
        for count in (500, 501):
            _require(
                errors,
                filename,
                payload,
                f"total_object_count_{count}",
                _equals(count),
            )
            _require(
                errors,
                filename,
                payload,
                f"returned_count_{count}",
                lambda value: _is_int(value) and 0 < value <= 500,
            )
            _require(
                errors,
                filename,
                payload,
                f"omitted_count_{count}",
                lambda value: _is_int(value) and value >= 0,
            )
            _require(errors, filename, payload, f"truncated_{count}", true)
            _require(
                errors,
                filename,
                payload,
                f"response_line_bytes_{count}",
                lambda value: _is_int(value) and 0 < value <= MAX_RESPONSE_BYTES,
            )
        _validate_heartbeat_measurement(errors, filename, payload, "heartbeat_500")
        _validate_heartbeat_measurement(errors, filename, payload, "heartbeat_501")
        for count in (500, 501):
            total = _value_at(payload, f"total_object_count_{count}")
            returned = _value_at(payload, f"returned_count_{count}")
            omitted = _value_at(payload, f"omitted_count_{count}")
            if (
                _is_int(total)
                and _is_int(returned)
                and _is_int(omitted)
                and total - returned != omitted
            ):
                errors.append(f"invalid_relation:{filename}:object_counts_{count}")
        nested_count = sum(
            value
            for value in (
                _value_at(payload, "heartbeat_500.sample_count"),
                _value_at(payload, "heartbeat_501.sample_count"),
            )
            if _is_int(value)
        )
        aggregate_count = _value_at(payload, "heartbeat_sample_count")
        if _is_int(aggregate_count) and aggregate_count != nested_count:
            errors.append(f"invalid_relation:{filename}:heartbeat_sample_count")
        nested_maxima = [
            value
            for value in (
                _value_at(payload, "heartbeat_500.maximum_gap_ms"),
                _value_at(payload, "heartbeat_501.maximum_gap_ms"),
            )
            if _is_number(value)
        ]
        aggregate_maximum = _value_at(payload, "maximum_heartbeat_gap_ms")
        if (
            len(nested_maxima) == 2
            and _is_number(aggregate_maximum)
            and aggregate_maximum != max(nested_maxima)
        ):
            errors.append(f"invalid_relation:{filename}:maximum_heartbeat_gap")
        return

    if fixture == "observer_callbacks":
        for field in (
            "binding_attached",
            "document_lifecycle_available",
            "object_lifecycle_available",
            "create_callback_on_gui_thread",
            "label_change_preserved_object_id",
            "name_change_rotated_or_failed_closed",
            "delete_invalidated_old_id",
            "delete_recreate_new_epoch_and_id",
            "document_close_invalidated_objects",
            "stop_detached_binding",
            "post_detach_isolated_from_new_generation",
            "callback_order_unambiguous",
        ):
            _require(errors, filename, payload, field, true)
        return

    if fixture in {"non_mutation_before", "non_mutation_after"}:
        _require(errors, filename, payload, "comparison_id", _is_nonempty_string)
        observations = _value_at(payload, "observations")
        if not isinstance(observations, dict):
            errors.append(f"invalid_field:{filename}:observations")
        else:
            missing = sorted(NON_MUTATION_OBSERVATIONS - set(observations))
            if missing:
                errors.append(f"missing_observations:{filename}:{','.join(missing)}")
            unexpected = sorted(set(observations) - NON_MUTATION_OBSERVATIONS)
            if unexpected:
                errors.append(f"unexpected_observations:{filename}:{','.join(unexpected)}")
            if any(value is None for value in observations.values()):
                errors.append(f"invalid_field:{filename}:observations")
        _require(errors, filename, payload, "forbidden_getter_calls", _equals(0))
        if fixture == "non_mutation_before":
            _require(errors, filename, payload, "fixture_setup_complete", true)
        else:
            _require(errors, filename, payload, "mutation_detected", false)
            _require(errors, filename, payload, "all_observable_unchanged", true)
            _require(errors, filename, payload, "observable_differences", _equals([]))
        return

    errors.append(f"unvalidated_fixture:{filename}")


def _validate_not_reproduced(
    errors: list[str],
    filename: str,
    payload: dict[str, Any],
) -> None:
    _require(errors, filename, payload, "race.attempted", _equals(True))
    _require(
        errors,
        filename,
        payload,
        "race.deterministic_fake_barrier_pass",
        _equals(True),
    )
    _require(
        errors,
        filename,
        payload,
        "race.reason_code",
        _equals("race_not_reproduced"),
    )
    _require(
        errors,
        filename,
        payload,
        "race.attempt_count",
        lambda value: _is_int(value) and value > 0,
    )
    _require(errors, filename, payload, "race.mixed_document_data", _equals(False))
    _require(errors, filename, payload, "race.late_success", _equals(False))


def _validate_cross_file_evidence(
    errors: list[str],
    payloads: dict[str, dict[str, Any]],
) -> None:
    before = payloads.get("non-mutation-before.json")
    after = payloads.get("non-mutation-after.json")
    if before is None or after is None:
        return
    before_id = _value_at(before, "comparison_id")
    after_id = _value_at(after, "comparison_id")
    if before_id is not _MISSING and after_id is not _MISSING and before_id != after_id:
        errors.append("comparison_mismatch:non-mutation-before-after")
    before_observations = _value_at(before, "observations")
    after_observations = _value_at(after, "observations")
    if (
        isinstance(before_observations, dict)
        and isinstance(after_observations, dict)
        and before_observations != after_observations
    ):
        errors.append("observation_mismatch:non-mutation-before-after")


def _validate_exact_report_value(
    errors: list[str],
    text: str,
    *,
    label: str,
    expected: str,
    error_label: str,
) -> None:
    values = re.findall(
        rf"^{re.escape(label)}:\s*(.*?)\s*$",
        text,
        flags=re.MULTILINE,
    )
    if values != [expected]:
        errors.append(f"invalid_report_result:{error_label}")


def _validate_single_report_command(errors: list[str], text: str) -> None:
    values = re.findall(
        r"^Evidence scan command:\s*(.*?)\s*$",
        text,
        flags=re.MULTILINE,
    )
    if len(values) != 1 or not values[0].strip():
        errors.append("missing_report_value:evidence_scan_command")


def validate_evidence(
    evidence_dir: Path = DEFAULT_EVIDENCE_DIR,
    *,
    allow_pending: bool = False,
) -> list[str]:
    errors: list[str] = []
    validated_payloads: dict[str, dict[str, Any]] = {}
    for filename in REQUIRED_JSON_FILES:
        expected_fixture = REQUIRED_JSON_FIXTURES[filename]
        path = evidence_dir / filename
        if not path.is_file():
            errors.append(f"missing:{filename}")
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            errors.append(f"invalid_json:{filename}")
            continue
        if not isinstance(payload, dict):
            errors.append(f"not_object:{filename}")
            continue
        if payload.get("status") == PENDING_MARKER:
            if not allow_pending:
                errors.append(f"pending:{filename}")
            continue
        missing = sorted(REQUIRED_REAL_FIELDS - set(payload))
        if missing:
            errors.append(f"missing_fields:{filename}:{','.join(missing)}")
        if payload.get("fixture") != expected_fixture:
            errors.append(f"fixture_mismatch:{filename}")
        _validate_common_runtime_fields(errors, filename, payload)
        status = payload.get("status")
        if status == "not_reproduced":
            if expected_fixture not in ALLOWED_NOT_REPRODUCED_FIXTURES:
                errors.append(f"not_reproduced:{filename}")
            else:
                _validate_not_reproduced(errors, filename, payload)
        elif status != "pass":
            errors.append(f"invalid_status:{filename}")
        else:
            _validate_pass_fixture(errors, filename, expected_fixture, payload)
        validated_payloads[filename] = payload

    _validate_cross_file_evidence(errors, validated_payloads)

    report = evidence_dir / REQUIRED_REPORT
    if not report.is_file():
        errors.append(f"missing:{REQUIRED_REPORT}")
    else:
        text = report.read_text(encoding="utf-8")
        if PENDING_MARKER in text:
            if not allow_pending:
                errors.append(f"pending:{REQUIRED_REPORT}")
        else:
            for heading in (
                "## Observation API map",
                "## Before and after comparison",
                "## Unsupported observations",
                "## Evidence scan",
                "## Final result",
            ):
                if heading not in text:
                    errors.append(f"missing_report_section:{heading}")
            for label, expected, error_label in (
                ("Final result", "PASS", "final_result"),
                ("Evidence scan result", "PASS", "evidence_scan_result"),
                ("Listener cleanup", "PASS", "listener_cleanup"),
                ("Observer detach", "PASS", "observer_detach"),
                ("Report View traceback", "NONE", "report_view_traceback"),
            ):
                _validate_exact_report_value(
                    errors,
                    text,
                    label=label,
                    expected=expected,
                    error_label=error_label,
                )
            _validate_single_report_command(errors, text)
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-dir", type=Path, default=DEFAULT_EVIDENCE_DIR)
    parser.add_argument("--allow-pending", action="store_true")
    args = parser.parse_args()
    errors = validate_evidence(args.evidence_dir, allow_pending=args.allow_pending)
    if errors:
        for error in errors:
            print(error)
        return 1
    print("006D evidence validation passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
