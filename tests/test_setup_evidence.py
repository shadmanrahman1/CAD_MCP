from __future__ import annotations

import json
import re
from pathlib import Path


def test_noninteractive_runtime_evidence_is_complete_and_sanitized() -> None:
    repository = Path(__file__).resolve().parents[1]
    evidence_root = repository / "tests" / "evidence" / "setup-doctor"
    required = (
        "bridge-stopped.json",
        "bridge-running.json",
        "isolated-scenarios.json",
        "bundle-fresh-install.json",
        "codex-client.json",
        "cleanup.json",
    )
    for filename in required:
        text = (evidence_root / filename).read_text(encoding="utf-8")
        payload = json.loads(text)
        assert payload["passed"] is True
        assert "Traceback" not in text
        assert "F:\\Skill_WORK" not in text
        assert "G:\\FREECAD" not in text
        assert not re.search(r"(?i)(token|password|secret)\s*[=:]\s*[A-Za-z0-9+/]{16,}", text)


def test_real_bridge_evidence_is_read_only_and_cleaned_up() -> None:
    repository = Path(__file__).resolve().parents[1]
    evidence_root = repository / "tests" / "evidence" / "setup-doctor"
    running = json.loads((evidence_root / "bridge-running.json").read_text(encoding="utf-8"))
    cleanup = json.loads((evidence_root / "cleanup.json").read_text(encoding="utf-8"))

    assert running["listener_during"] is True
    assert running["bridge_methods_sent"] == ["bridge.handshake"]
    assert running["cad_document_method_sent"] is False
    assert running["cad_document_opened"] is False
    assert running["cad_document_modified"] is False
    assert running["credential_disclosed"] is False
    assert cleanup["listener_after"] is False
    assert cleanup["freecad_running_after"] is False
    assert cleanup["controller_running_after"] is False
    assert cleanup["preexisting_processes_targeted"] is False
    assert cleanup["token_persisted"] is False

    codex = json.loads((evidence_root / "codex-client.json").read_text(encoding="utf-8"))
    assert set(codex["tool_calls"]) == {"cadforge_health", "cadforge_capabilities"}
    assert len(codex["tool_calls"]) == 2
    assert codex["bridge_credential_provided"] is False
    assert codex["repository_write_requested"] is False


def test_external_client_report_preserves_client_boundary() -> None:
    repository = Path(__file__).resolve().parents[1]
    report = (repository / "tests" / "evidence" / "setup-doctor" / "external-clients.md").read_text(
        encoding="utf-8"
    )
    assert "Codex" in report and "five tools" in report
    assert "Claude Code" in report
    assert "EXTERNAL BLOCKER" in report
    assert "No Claude session or Claude MCP pass is claimed" in report
    assert "MODULE_NOT_FOUND" in report
