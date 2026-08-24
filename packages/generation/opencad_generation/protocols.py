"""Internal provider seam for repair proposals (model-agnostic boundary)."""

from __future__ import annotations

from typing import Protocol

from opencad_generation.repair import RepairContext, RepairProposal


class RepairProvider(Protocol):
    """CADForge-owned repair boundary; Core ships no vendor implementations."""

    def provide(self, context: RepairContext) -> RepairProposal | None: ...
