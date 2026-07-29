from __future__ import annotations

from pathlib import Path


def test_handshake_milestone_does_not_include_forbidden_runtime_tools() -> None:
    source_roots = [Path("apps")]
    forbidden = (
        "execute_python",
        "execute_code",
        "save_document",
        "export_step",
        "graph_memory",
    )
    combined = "\n".join(
        path.read_text(encoding="utf-8") for root in source_roots for path in root.rglob("*.py")
    )

    for marker in forbidden:
        assert marker not in combined
    assert not Path("apps/freecad_addon/OpenCADBridge/command_queue.py").exists()


def test_006e_exposes_only_internal_read_only_document_inspection() -> None:
    mcp_server = Path("apps/mcp_server/opencad_mcp/server.py").read_text(encoding="utf-8")
    bridge_server = Path("apps/freecad_addon/OpenCADBridge/bridge_server.py").read_text(
        encoding="utf-8"
    )
    document_protocol = Path("packages/protocol/opencad_protocol/document.py").read_text(
        encoding="utf-8"
    )
    adapter = Path("apps/freecad_addon/OpenCADBridge/readonly_adapter.py").read_text(
        encoding="utf-8"
    )
    object_adapter = Path("apps/freecad_addon/OpenCADBridge/object_listing_adapter.py").read_text(
        encoding="utf-8"
    )
    dependency_adapter = Path(
        "apps/freecad_addon/OpenCADBridge/dependency_graph_adapter.py"
    ).read_text(encoding="utf-8")
    dependency_protocol = Path(
        "packages/protocol/opencad_protocol/dependency_inspection.py"
    ).read_text(encoding="utf-8")

    assert "document.get_active" not in mcp_server
    assert "document.get_dependency_graph" not in mcp_server
    assert "document.list_objects" not in mcp_server
    assert "document.get_active" in document_protocol
    assert "document.get_dependency_graph" in dependency_protocol
    assert "DOCUMENT_GET_ACTIVE_METHOD" in bridge_server
    assert "DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD" in bridge_server
    assert "DOCUMENT_LIST_OBJECTS_METHOD" in bridge_server
    assert "ObjectSummary" not in adapter
    assert ".recompute(" not in adapter
    assert ".recompute(" not in object_adapter
    for forbidden_read in (
        ".Shape",
        ".State",
        ".PropertiesList",
        ".InList",
        ".OutList",
        "getPropertyByName",
    ):
        assert forbidden_read not in object_adapter
    for marker in (
        "saveAs(",
        "saveCopy(",
        "openDocument(",
        "closeDocument(",
        "export(",
        "execute_python",
    ):
        assert marker not in adapter
        assert marker not in object_adapter
        assert marker not in dependency_adapter

    assert ".OutList" in dependency_adapter
    for forbidden_dependency_read in (
        ".InList",
        "getOutList",
        "getInList",
        "OutListRecursive",
        "InListRecursive",
        ".Shape",
        ".Placement",
        ".Group",
        "ExpressionEngine",
        "getPropertyByName",
        ".recompute(",
    ):
        assert forbidden_dependency_read not in dependency_adapter


def test_006e_architecture_record_documents_revision_and_cleanup_contract() -> None:
    adr = Path("docs/adr/ADR-0003-prepared-inspection-generation-state.md").read_text(
        encoding="utf-8"
    )
    dependency_adr = Path("docs/adr/ADR-0004-dependency-inspection.md").read_text(encoding="utf-8")

    assert "Every valid current-generation object-change callback" in adr
    assert "Only a `Name` callback removes the object's identity entry" in adr
    assert "from `ATTEMPT` to either `GRAPH`" in adr
    assert "`GRAPH -> CLEARED` exactly once" in adr
    assert "same coordinator" in adr
    for decision in (
        "default, non-recursive document-DAG link view",
        "K(P) = deduplicated valid direct relations",
        "C(P) = first 2,000 members",
        "HANDLES -> DELEGATED",
        "ATTEMPT -> GRAPH -> CLEARED",
        "65,536 bytes including newline",
        "No public",
    ):
        assert decision in dependency_adr
