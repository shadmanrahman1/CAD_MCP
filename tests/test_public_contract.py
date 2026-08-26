from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest
from opencad_mcp.public_contract import (
    MAX_PUBLIC_RESULT_BYTES,
    PUBLIC_TOOL_NAMES,
    CapabilitiesInput,
    DependenciesInput,
    DependenciesToolResult,
    DependencyGraphData,
    HealthInput,
    HealthToolResult,
    ListObjectsInput,
    ListObjectsToolResult,
    ObjectListData,
    PublicDependencyEdge,
    PublicDependencyNode,
    PublicError,
    PublicErrorCode,
    PublicObjectSummary,
    PublicQuantityPropertyValue,
)
from pydantic import ValidationError


def test_public_surface_names_are_exact_and_stable() -> None:
    assert PUBLIC_TOOL_NAMES == (
        "cadforge_active_document",
        "cadforge_capabilities",
        "cadforge_dependencies",
        "cadforge_health",
        "cadforge_inspect_object",
        "cadforge_list_objects",
        "cadforge_generation_capabilities",
        "cadforge_generate",
        "cadforge_hierarchy",
    )


@pytest.mark.parametrize(
    ("model", "payload"),
    [
        (HealthInput, {"detail": "basic", "unexpected": True}),
        (CapabilitiesInput, {"unexpected": True}),
        (ListObjectsInput, {"limit": 1, "unexpected": True}),
        (DependenciesInput, {"depth": 1, "unexpected": True}),
    ],
)
def test_public_inputs_reject_unknown_fields(model: type[object], payload: object) -> None:
    with pytest.raises(ValidationError):
        model.model_validate(payload)  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    "payload",
    [
        {"limit": 0},
        {"limit": 101},
        {"limit": 2**128},
        {"limit": True},
        {"cursor": ""},
        {"cursor": "x" * 257},
    ],
)
def test_object_list_input_enforces_strict_bounds(payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ListObjectsInput.model_validate(payload)


@pytest.mark.parametrize(
    "payload",
    [
        {"depth": 2},
        {"max_nodes": 101},
        {"max_edges": 101},
        {"max_nodes": 2**128},
        {"max_nodes": True},
    ],
)
def test_dependency_input_enforces_direct_bounded_graph(payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        DependenciesInput.model_validate(payload)


def test_result_contract_requires_exactly_one_of_data_or_error() -> None:
    base = {
        "request_id": "req_contract",
        "generated_at": datetime(2026, 8, 1, tzinfo=UTC),
    }
    with pytest.raises(ValidationError):
        HealthToolResult(ok=True, data=None, **base)
    with pytest.raises(ValidationError):
        HealthToolResult(
            ok=False,
            data=None,
            error=None,
            **base,
        )


def test_public_error_is_typed_bounded_and_never_accepts_unknown_detail() -> None:
    error = PublicError(
        code=PublicErrorCode.INVALID_REQUEST,
        message="The public tool request is invalid.",
        recovery="Use only documented fields.",
        retryable=False,
        request_id="req_error",
    )
    assert error.model_dump(mode="json", by_alias=True)["schema"] == "cadforge.error/0.7"
    with pytest.raises(ValidationError):
        PublicError.model_validate(
            {
                **error.model_dump(mode="json", by_alias=True),
                "traceback": "secret",
            }
        )


@pytest.mark.parametrize(
    "payload",
    [
        {"kind": "quantity", "number": 361.0, "unit": "deg", "display": "361 deg"},
        {"kind": "quantity", "number": 10.0, "unit": "mm", "display": "10 centimetres"},
        {"kind": "quantity", "number": -0.0, "unit": "mm", "display": "0 mm"},
        {"kind": "quantity", "number": 10, "unit": "mm", "display": "10 mm"},
    ],
)
def test_public_quantity_variant_rejects_noncanonical_or_confused_values(
    payload: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        PublicQuantityPropertyValue.model_validate(payload)


def test_worst_case_public_graph_budget_fits_result_ceiling() -> None:
    nodes = tuple(
        PublicDependencyNode(
            object_ref=f"obj_{index:022d}",
            label="L" * 256,
            type_id="T" * 128,
        )
        for index in range(100)
    )
    edges = tuple(
        PublicDependencyEdge(
            source_object_ref=f"obj_{index:022d}",
            target_object_ref=f"obj_{index - 1:022d}",
            relation="depends_on",
        )
        for index in range(1, 100)
    ) + (
        PublicDependencyEdge(
            source_object_ref="obj_0000000000000000000099",
            target_object_ref="obj_0000000000000000000000",
            relation="depends_on",
        ),
    )
    result = DependenciesToolResult(
        request_id="req_graph_bound",
        generated_at=datetime(2026, 8, 1, tzinfo=UTC),
        ok=True,
        data=DependencyGraphData(
            document_ref="doc_0000000000000000000001",
            revision="snap_0000000000000000000001",
            depth=1,
            edge_direction="dependent_to_dependency",
            nodes=nodes,
            edges=edges,
            omitted_node_count=0,
            omitted_edge_count=0,
            interpretation=(
                "Direct FreeCAD OutList dependencies only; no semantic hierarchy or impact claim."
            ),
        ),
    )
    wire = json.dumps(
        result.model_dump(mode="json", by_alias=True),
        ensure_ascii=True,
        allow_nan=False,
        separators=(",", ":"),
    ).encode("utf-8")
    assert len(wire) <= MAX_PUBLIC_RESULT_BYTES


def test_worst_case_public_object_page_fits_result_ceiling() -> None:
    objects = tuple(
        PublicObjectSummary(
            object_ref=f"obj_{index:022d}",
            internal_name="N" * 128,
            label="L" * 256,
            type_id="T" * 128,
            visibility="unknown",
        )
        for index in range(100)
    )
    result = ListObjectsToolResult(
        request_id="req_object_bound",
        generated_at=datetime(2026, 8, 1, tzinfo=UTC),
        ok=True,
        data=ObjectListData(
            document_ref="doc_0000000000000000000001",
            revision="rev_00000000000000000000000000000000",
            identity_session_ref="ids_0000000000000000000001",
            total_object_count=100,
            accessible_object_count=100,
            offset=0,
            returned_count=100,
            objects=objects,
            source_truncated=False,
            source_omitted_object_count=0,
        ),
    )
    wire = json.dumps(
        result.model_dump(mode="json", by_alias=True),
        ensure_ascii=True,
        allow_nan=False,
        separators=(",", ":"),
    ).encode("utf-8")
    assert len(wire) <= MAX_PUBLIC_RESULT_BYTES
