"""Immutable lifecycle and identity state for one bridge generation."""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from enum import Enum
from typing import Any

from opencad_protocol.identity import (
    DocumentSessionId,
    IdentitySessionId,
    ObjectSessionId,
)


class LifecycleState(str, Enum):
    PROVISIONAL = "provisional"
    LIVE = "live"
    DEAD = "dead"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class DocumentLifecycleRecord:
    document_ref: Callable[[], Any | None]
    epoch: object
    state: LifecycleState


@dataclass(frozen=True)
class ClosedDocumentTombstone:
    document_ref: Callable[[], Any | None]
    epoch: object
    internal_name: str


@dataclass(frozen=True)
class ObjectLifecycleRecord:
    object_ref: Callable[[], Any | None]
    document_ref: Callable[[], Any | None]
    epoch: object
    document_epoch: object
    internal_name_at_registration: str
    state: LifecycleState


@dataclass(frozen=True)
class ObjectTombstone:
    object_ref: Callable[[], Any | None]
    epoch: object
    document_epoch: object
    internal_name_at_deletion: str
    event_sequence: int
    pending_recreate: bool


@dataclass(frozen=True)
class ObjectRecreateCandidate:
    object_ref: Callable[[], Any | None]
    document_ref: Callable[[], Any | None]
    epoch: object
    document_epoch: object
    tombstone_epoch: object
    internal_name: str


@dataclass(frozen=True)
class DocumentIdentityEntry:
    document_id: DocumentSessionId
    document_ref: Callable[[], Any | None]
    lifecycle_epoch: object
    generation_marker: object


@dataclass(frozen=True)
class ObjectIdentityEntry:
    object_id: ObjectSessionId
    document_id: DocumentSessionId
    object_ref: Callable[[], Any | None]
    object_lifecycle_epoch: object
    document_lifecycle_epoch: object
    internal_name_at_assignment: str
    generation_marker: object


@dataclass(frozen=True)
class BridgeGenerationState:
    active: bool
    revision: int
    generation_marker: object
    identity_session_id: IdentitySessionId | None = None
    document_lifecycle_records: tuple[DocumentLifecycleRecord, ...] = ()
    closed_document_tombstones: tuple[ClosedDocumentTombstone, ...] = ()
    object_lifecycle_records: tuple[ObjectLifecycleRecord, ...] = ()
    object_tombstones: tuple[ObjectTombstone, ...] = ()
    object_recreate_candidates: tuple[ObjectRecreateCandidate, ...] = ()
    pending_object_create_epochs: tuple[object, ...] = ()
    closed_document_names: tuple[str, ...] = ()
    document_lifecycle_available: bool = False
    object_lifecycle_available: bool = False
    observer_backed: bool = False
    document_entries: tuple[DocumentIdentityEntry, ...] = ()
    object_entries: tuple[ObjectIdentityEntry, ...] = ()
    issued_ids: frozenset[str] = frozenset()
    object_event_sequence: int = 0


class BridgeGenerationStateCoordinator:
    """Own one immutable state reference and the generation's only state lock."""

    def __init__(self, *, owner_thread_id: int | None = None) -> None:
        self.owner_thread_id = owner_thread_id or threading.get_ident()
        self._lock = threading.Lock()
        self._state = BridgeGenerationState(
            active=True,
            revision=0,
            generation_marker=object(),
        )

    @property
    def state(self) -> BridgeGenerationState:
        with self._lock:
            return self._state

    def assert_owner_thread(self) -> None:
        if threading.get_ident() != self.owner_thread_id:
            raise RuntimeError("identity_thread_violation")

    def initialize_identity(
        self,
        identity_session_id: IdentitySessionId,
    ) -> BridgeGenerationState:
        self.assert_owner_thread()
        with self._lock:
            current = self._state
            if not current.active or current.identity_session_id is not None:
                raise RuntimeError("identity_generation_failed")
            self._state = replace(
                current,
                revision=current.revision + 1,
                identity_session_id=identity_session_id,
                issued_ids=frozenset({str(identity_session_id)}),
            )
            return self._state

    def replace_if_current(
        self,
        base_state: BridgeGenerationState,
        next_state: BridgeGenerationState,
    ) -> bool:
        """Swap one prebuilt state after exact generation/reference validation."""

        self.assert_owner_thread()
        with self._lock:
            return self._replace_if_current_locked(base_state, next_state)

    def replace_from_owner(
        self,
        builder: Callable[[BridgeGenerationState], BridgeGenerationState],
    ) -> BridgeGenerationState:
        """Apply one small owner-thread lifecycle mutation."""

        self.assert_owner_thread()
        with self._lock:
            current = self._state
            next_state = builder(current)
            if next_state is current:
                return current
            if (
                next_state.generation_marker is not current.generation_marker
                or next_state.revision != current.revision + 1
            ):
                raise RuntimeError("invalid generation state replacement")
            self._state = next_state
            return next_state

    def commit_prepared(
        self,
        base_state: BridgeGenerationState,
        next_state: BridgeGenerationState,
    ) -> bool:
        """Commit a prepared state while the caller owns the completion lock."""

        with self._lock:
            return self._replace_if_current_locked(base_state, next_state)

    def activate_lifecycle(self, *, observer_backed: bool, objects: bool) -> None:
        self.assert_owner_thread()
        with self._lock:
            current = self._state
            if not current.active:
                raise RuntimeError("identity_lifecycle_unavailable")
            self._state = replace(
                current,
                revision=current.revision + 1,
                document_lifecycle_available=True,
                object_lifecycle_available=objects,
                observer_backed=observer_backed,
            )

    def fail_capabilities(
        self,
        *,
        document: bool,
        objects: bool,
    ) -> BridgeGenerationState:
        """Fail lifecycle capabilities without dereferencing any proxy."""

        clearable_references: list[Callable[[], Any | None]] = []
        with self._lock:
            current = self._state
            if not current.active:
                return current
            clear_document = document
            clear_objects = objects or document
            if clear_document:
                clearable_references.extend(
                    record.document_ref for record in current.document_lifecycle_records
                )
                clearable_references.extend(
                    tombstone.document_ref for tombstone in current.closed_document_tombstones
                )
                clearable_references.extend(
                    entry.document_ref for entry in current.document_entries
                )
            if clear_objects:
                clearable_references.extend(
                    record.object_ref for record in current.object_lifecycle_records
                )
                clearable_references.extend(
                    tombstone.object_ref for tombstone in current.object_tombstones
                )
                clearable_references.extend(
                    candidate.object_ref for candidate in current.object_recreate_candidates
                )
                clearable_references.extend(entry.object_ref for entry in current.object_entries)
            next_state = replace(
                current,
                revision=current.revision + 1,
                document_lifecycle_available=(
                    False if document else current.document_lifecycle_available
                ),
                object_lifecycle_available=(
                    False if clear_objects else current.object_lifecycle_available
                ),
                observer_backed=False if clear_document else current.observer_backed,
                document_lifecycle_records=(
                    () if clear_document else current.document_lifecycle_records
                ),
                closed_document_tombstones=(
                    () if clear_document else current.closed_document_tombstones
                ),
                object_lifecycle_records=(
                    () if clear_objects else current.object_lifecycle_records
                ),
                object_tombstones=(() if clear_objects else current.object_tombstones),
                object_recreate_candidates=(
                    () if clear_objects else current.object_recreate_candidates
                ),
                pending_object_create_epochs=(
                    () if clear_objects else current.pending_object_create_epochs
                ),
                closed_document_names=(() if clear_document else current.closed_document_names),
                document_entries=(() if clear_document else current.document_entries),
                object_entries=(() if clear_objects else current.object_entries),
            )
            self._state = next_state
        clear_references(clearable_references)
        return next_state

    def _replace_if_current_locked(
        self,
        base_state: BridgeGenerationState,
        next_state: BridgeGenerationState,
    ) -> bool:
        current = self._state
        if (
            not current.active
            or current is not base_state
            or current.revision != base_state.revision
            or next_state.generation_marker is not current.generation_marker
            or next_state.revision != current.revision + 1
        ):
            return False
        self._state = next_state
        return True

    def clear(self) -> None:
        self.assert_owner_thread()
        clearable_references: list[Callable[[], Any | None]] = []
        with self._lock:
            current = self._state
            if not current.active:
                return
            clearable_references.extend(
                record.document_ref for record in current.document_lifecycle_records
            )
            clearable_references.extend(
                tombstone.document_ref for tombstone in current.closed_document_tombstones
            )
            clearable_references.extend(
                record.object_ref for record in current.object_lifecycle_records
            )
            clearable_references.extend(
                tombstone.object_ref for tombstone in current.object_tombstones
            )
            clearable_references.extend(
                candidate.object_ref for candidate in current.object_recreate_candidates
            )
            clearable_references.extend(entry.document_ref for entry in current.document_entries)
            clearable_references.extend(entry.object_ref for entry in current.object_entries)
            self._state = BridgeGenerationState(
                active=False,
                revision=current.revision + 1,
                generation_marker=current.generation_marker,
            )
        clear_references(clearable_references)


def clear_references(
    references: list[Callable[[], Any | None]] | tuple[Callable[[], Any | None], ...],
) -> None:
    seen: set[int] = set()
    for reference in references:
        marker = id(reference)
        if marker in seen:
            continue
        seen.add(marker)
        clear = getattr(reference, "clear", None)
        if callable(clear):
            clear()
