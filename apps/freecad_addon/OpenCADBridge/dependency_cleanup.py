"""Exact-once provisional-reference cleanup for dependency inspection."""

from __future__ import annotations

from enum import Enum
from typing import Any

try:
    from .generation_state import clear_references
except ImportError:  # Staged FreeCAD add-on imports modules from its root directory.
    from generation_state import clear_references  # type: ignore


class _CandidateLeaseState(str, Enum):
    HANDLES = "handles"
    DELEGATED = "delegated"
    BATCH = "batch"
    CLEARED = "cleared"


class _TargetLeaseState(str, Enum):
    ATTEMPT = "attempt"
    GRAPH = "graph"
    CLEARED = "cleared"


class CandidateReferenceLease:
    """Own provisional candidate references until a prepared batch takes over."""

    def __init__(self) -> None:
        self._state = _CandidateLeaseState.HANDLES
        self._references: list[Any] = []

    def add(self, handle: Any) -> None:
        if self._state != _CandidateLeaseState.HANDLES:
            raise RuntimeError("candidate_reference_lease_inactive")
        if not getattr(handle, "provisional", False):
            return
        reference = handle.object_ref
        if not any(existing is reference for existing in self._references):
            self._references.append(reference)

    def handoff_to_batch(self) -> bool:
        if self._state != _CandidateLeaseState.HANDLES:
            return False
        self._state = _CandidateLeaseState.DELEGATED
        return True

    def complete_batch_handoff(self) -> bool:
        if self._state != _CandidateLeaseState.DELEGATED:
            return False
        self._references.clear()
        self._state = _CandidateLeaseState.BATCH
        return True

    def clear_if_handles_owner(self) -> None:
        if self._state != _CandidateLeaseState.HANDLES:
            return
        self._clear_owned()

    def clear_if_delegated_owner(self) -> None:
        if self._state != _CandidateLeaseState.DELEGATED:
            return
        self._clear_owned()

    def _clear_owned(self) -> None:
        references = tuple(self._references)
        self._references.clear()
        self._state = _CandidateLeaseState.CLEARED
        clear_references(references)


class TargetReferenceLease:
    """Share one state-qualified cleanup authority across attempt and graph."""

    def __init__(self) -> None:
        self._state = _TargetLeaseState.ATTEMPT
        self._references: list[Any] = []

    def add(self, handle: Any) -> None:
        if self._state != _TargetLeaseState.ATTEMPT:
            raise RuntimeError("target_reference_lease_inactive")
        if not getattr(handle, "provisional", False):
            return
        reference = handle.object_ref
        if not any(existing is reference for existing in self._references):
            self._references.append(reference)

    def transfer_to_graph(self) -> bool:
        if self._state != _TargetLeaseState.ATTEMPT:
            return False
        self._state = _TargetLeaseState.GRAPH
        return True

    def clear_if_attempt_owner(self) -> None:
        if self._state != _TargetLeaseState.ATTEMPT:
            return
        references = self._claim_cleared()
        clear_references(references)

    def claim_graph_cleanup(self) -> tuple[Any, ...] | None:
        if self._state != _TargetLeaseState.GRAPH:
            return None
        return self._claim_cleared()

    def _claim_cleared(self) -> tuple[Any, ...]:
        references = tuple(self._references)
        self._references.clear()
        self._state = _TargetLeaseState.CLEARED
        return references


class GraphPreparedStateChange:
    """Gate inner prepared cleanup and target cleanup through one lease claim."""

    def __init__(self, inner_change: Any, target_lease: TargetReferenceLease) -> None:
        self._inner_change = inner_change
        self._target_lease = target_lease

    @property
    def coordinator(self) -> Any:
        return self._inner_change.coordinator

    @property
    def base_state(self) -> Any:
        return self._inner_change.base_state

    @property
    def next_state(self) -> Any:
        return self._inner_change.next_state

    def discard(self) -> None:
        references = self._target_lease.claim_graph_cleanup()
        if references is None:
            return
        try:
            self._inner_change.discard()
        finally:
            clear_references(references)

    def release_after_commit(self) -> None:
        references = self._target_lease.claim_graph_cleanup()
        if references is None:
            return
        try:
            self._inner_change.release_after_commit()
        finally:
            clear_references(references)
