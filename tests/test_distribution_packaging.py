from __future__ import annotations

import tomllib
from pathlib import Path


def test_sdist_has_an_exact_runtime_source_allowlist() -> None:
    repository = Path(__file__).resolve().parents[1]
    configuration = tomllib.loads((repository / "pyproject.toml").read_text(encoding="utf-8"))
    includes = configuration["tool"]["hatch"]["build"]["targets"]["sdist"]["include"]

    assert includes == [
        "/apps/mcp_server/opencad_mcp",
        "/packages/designspec/opencad_designspec",
        "/packages/generation/opencad_generation",
        "/packages/freecad_adapter/opencad_freecad_adapter",
        "/packages/protocol/opencad_protocol",
        "/LICENSE",
        "/README.md",
        "/pyproject.toml",
        "/uv.lock",
    ]
    assert not any(
        forbidden in entry
        for entry in includes
        for forbidden in (".cache", ".venv", "tests", "docs", "dist")
    )
    assert configuration["tool"]["hatch"]["build"]["exclude"] == [
        "**/__pycache__/**",
        "**/*.pyc",
        "**/*.pyo",
    ]
