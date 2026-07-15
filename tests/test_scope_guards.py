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
