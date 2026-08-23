"""Generation-owned FreeCAD document and object lifecycle tracking."""

from __future__ import annotations

import threading
import weakref
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

from opencad_protocol.limits import (
    MAX_DOCUMENT_OBJECT_COUNT,
    MAX_INTERNAL_NAME_LENGTH,
    MAX_OBJECTS_PER_RESPONSE,
)

try:
    from .generation_state import (
        BridgeGenerationState,
        BridgeGenerationStateCoordinator,
        ClosedDocumentTombstone,
        DocumentLifecycleRecord,
        LifecycleState,
        ObjectLifecycleRecord,
        ObjectRecreateCandidate,
        ObjectTombstone,
        clear_references,
    )
except ImportError:  # Staged FreeCAD add-on imports modules from its root directory.
    from generation_state import (  # type: ignore
        BridgeGenerationState,
        BridgeGenerationStateCoordinator,
        ClosedDocumentTombstone,
        DocumentLifecycleRecord,
        LifecycleState,
        ObjectLifecycleRecord,
        ObjectRecreateCandidate,
        ObjectTombstone,
        clear_references,
    )


class DocumentLifecycleError(RuntimeError):
    """Stable internal lifecycle failure safe to classify by code."""

    def __init__(self, message_code: str) -> None:
        super().__init__(message_code)
        self.message_code = message_code


@dataclass(frozen=True)
class DocumentLifecycleHandle:
    """Private proof that a document belongs to one live lifecycle epoch."""

    document_ref: Callable[[], Any | None]
    epoch: object
    base_state: BridgeGenerationState | None = None


@dataclass(frozen=True)
class ObjectLifecycleHandle:
    """Private proof that an object belongs to one document lifecycle epoch."""

    object_ref: Callable[[], Any | None]
    document_ref: Callable[[], Any | None]
    epoch: object
    document_epoch: object
    base_state: BridgeGenerationState
    provisional: bool


class _StrongDocumentReference:
    """Observer-owned fallback for proxies that reject weak references."""

    def __init__(self, value: Any) -> None:
        self._value = value

    def __call__(self) -> Any | None:
        return self._value

    def clear(self) -> None:
        self._value = None


_StrongObjectReference = _StrongDocumentReference


class DocumentLifecycleTracker:
    """Compatibility facade over one combined immutable generation state."""

    def __init__(
        self,
        *,
        owner_thread_id: int | None = None,
        coordinator: BridgeGenerationStateCoordinator | None = None,
    ) -> None:
        self._owner_thread_id = owner_thread_id or threading.get_ident()
        self._coordinator = coordinator or BridgeGenerationStateCoordinator(
            owner_thread_id=self._owner_thread_id
        )

    @property
    def coordinator(self) -> BridgeGenerationStateCoordinator:
        return self._coordinator

    @property
    def is_available(self) -> bool:
        state = self._coordinator.state
        return state.active and state.document_lifecycle_available

    @property
    def is_object_available(self) -> bool:
        state = self._coordinator.state
        return state.active and state.object_lifecycle_available

    @property
    def record_count(self) -> int:
        return len(self._coordinator.state.document_lifecycle_records)

    @property
    def object_record_count(self) -> int:
        return len(self._coordinator.state.object_lifecycle_records)

    @property
    def tombstone_count(self) -> int:
        return len(self._coordinator.state.object_tombstones)

    def assert_owner_thread(self) -> None:
        if threading.get_ident() != self._owner_thread_id:
            raise DocumentLifecycleError("identity_thread_violation")

    def is_owner_thread(self) -> bool:
        return threading.get_ident() == self._owner_thread_id

    def is_exact_pending_deleted_object(self, object_proxy: Any) -> bool:
        """Recognize one terminal deleted proxy without dereferencing it."""

        self.assert_owner_thread()
        state = self._coordinator.state
        if not state.active or not state.object_lifecycle_available:
            return False
        matches = [
            tombstone
            for tombstone in state.object_tombstones
            if tombstone.object_ref() is object_proxy and tombstone.pending_recreate
        ]
        return len(matches) == 1

    def activate(
        self,
        *,
        observer_backed: bool = False,
        object_backed: bool = False,
    ) -> None:
        self.assert_owner_thread()
        try:
            self._coordinator.activate_lifecycle(
                observer_backed=observer_backed,
                objects=object_backed,
            )
        except RuntimeError as exc:
            raise DocumentLifecycleError(str(exc)) from exc

    def probe_live(self, document: Any) -> DocumentLifecycleHandle:
        self.assert_owner_thread()
        state = self._coordinator.state
        if not state.active or not state.document_lifecycle_available:
            raise DocumentLifecycleError("identity_lifecycle_unavailable")
        if any(
            tombstone.document_ref() is document for tombstone in state.closed_document_tombstones
        ):
            raise DocumentLifecycleError("identity_lifecycle_unavailable")
        for record in state.document_lifecycle_records:
            if record.state == LifecycleState.LIVE and record.document_ref() is document:
                return DocumentLifecycleHandle(record.document_ref, record.epoch, state)
        document_name: str | None = None
        if state.document_lifecycle_records or state.closed_document_names:
            document_name = self._internal_name(document)
        if (
            state.observer_backed
            and document_name is not None
            and any(
                record.state == LifecycleState.LIVE
                and record.document_ref() is not None
                and self._internal_name(record.document_ref()) == document_name
                for record in state.document_lifecycle_records
            )
        ):
            raise DocumentLifecycleError("identity_lifecycle_unavailable")
        if state.closed_document_names and document_name in state.closed_document_names:
            raise DocumentLifecycleError("identity_lifecycle_unavailable")
        document_ref = self._make_reference(document, state, object_reference=False)
        return DocumentLifecycleHandle(document_ref, object(), state)

    def commit_live(
        self,
        document: Any,
        handle: DocumentLifecycleHandle,
        *,
        allow_closed_name: bool = False,
    ) -> bool:
        self.assert_owner_thread()
        if handle.document_ref() is not document:
            return False
        base = self._coordinator.state
        if (
            handle.base_state is not base
            or not base.active
            or not base.document_lifecycle_available
            or any(
                tombstone.document_ref() is document
                for tombstone in base.closed_document_tombstones
            )
            or (
                not allow_closed_name
                and base.closed_document_names
                and self._internal_name(document) in base.closed_document_names
            )
        ):
            return False
        for record in base.document_lifecycle_records:
            if record.state == LifecycleState.LIVE and record.document_ref() is document:
                return record.epoch is handle.epoch
        document_name = self._internal_name(document) if base.document_lifecycle_records else None
        if (
            base.observer_backed
            and document_name is not None
            and any(
                record.state == LifecycleState.LIVE
                and record.document_ref() is not None
                and self._internal_name(record.document_ref()) == document_name
                for record in base.document_lifecycle_records
            )
        ):
            return False
        retained = tuple(
            record
            for record in base.document_lifecycle_records
            if record.document_ref() is not None and record.document_ref() is not document
        )
        next_state = replace(
            base,
            revision=base.revision + 1,
            document_lifecycle_records=retained
            + (
                DocumentLifecycleRecord(
                    document_ref=handle.document_ref,
                    epoch=handle.epoch,
                    state=LifecycleState.LIVE,
                ),
            ),
        )
        return self._coordinator.replace_if_current(base, next_state)

    def register_live(self, document: Any) -> DocumentLifecycleHandle:
        handle = self.probe_live(document)
        if not self.commit_live(document, handle):
            raise DocumentLifecycleError("identity_generation_failed")
        return handle

    def register_created_document(
        self,
        document: Any,
        *,
        current_membership_proven: bool,
    ) -> bool:
        self.assert_owner_thread()
        state = self._coordinator.state
        if (
            not state.active
            or not state.document_lifecycle_available
            or not current_membership_proven
        ):
            self.fail_document_closed()
            return False
        if any(
            record.state == LifecycleState.LIVE and record.document_ref() is document
            for record in state.document_lifecycle_records
        ):
            self.fail_document_closed()
            return False
        document_name = self._internal_name(document)
        if any(
            record.state == LifecycleState.LIVE
            and record.document_ref() is not None
            and self._internal_name(record.document_ref()) == document_name
            for record in state.document_lifecycle_records
        ):
            self.fail_document_closed()
            return False
        matching_tombstones = [
            tombstone
            for tombstone in state.closed_document_tombstones
            if tombstone.internal_name == document_name
        ]
        if any(tombstone.document_ref() is document for tombstone in matching_tombstones) or (
            document_name in state.closed_document_names and not matching_tombstones
        ):
            self.fail_document_closed()
            return False
        try:
            document_ref = self._make_reference(
                document,
                state,
                object_reference=False,
            )
            handle = DocumentLifecycleHandle(document_ref, object(), state)
            if not self.commit_live(
                document,
                handle,
                allow_closed_name=True,
            ):
                self._discard_unused_reference(document_ref)
                raise DocumentLifecycleError("identity_generation_failed")
        except DocumentLifecycleError:
            self.fail_document_closed()
            return False
        state = self._coordinator.state
        if document_name not in state.closed_document_names:
            return True
        next_state = replace(
            state,
            revision=state.revision + 1,
            closed_document_names=tuple(
                name for name in state.closed_document_names if name != document_name
            ),
        )
        if not self._coordinator.replace_if_current(state, next_state):
            self.fail_document_closed()
            return False
        return True

    def mark_document_closed(self, document: Any) -> bool:
        state = self._coordinator.state
        if not state.active:
            return False
        self.assert_owner_thread()
        document_name = self._internal_name(document)
        matching = next(
            (
                record
                for record in state.document_lifecycle_records
                if record.state == LifecycleState.LIVE and record.document_ref() is document
            ),
            None,
        )
        if matching is None:
            return False
        if (
            document_name not in state.closed_document_names
            and len(state.closed_document_tombstones) >= MAX_DOCUMENT_OBJECT_COUNT
        ):
            self.fail_document_closed()
            return False
        removed_refs: list[Callable[[], Any | None]] = []
        removed_refs.extend(
            record.object_ref
            for record in state.object_lifecycle_records
            if record.document_epoch is matching.epoch
        )
        removed_refs.extend(
            tombstone.object_ref
            for tombstone in state.object_tombstones
            if tombstone.document_epoch is matching.epoch
        )
        removed_refs.extend(
            candidate.object_ref
            for candidate in state.object_recreate_candidates
            if candidate.document_epoch is matching.epoch
        )
        next_state = replace(
            state,
            revision=state.revision + 1,
            document_lifecycle_records=tuple(
                (replace(record, state=LifecycleState.DEAD) if record is matching else record)
                for record in state.document_lifecycle_records
            ),
            closed_document_tombstones=state.closed_document_tombstones
            + (
                ClosedDocumentTombstone(
                    document_ref=matching.document_ref,
                    epoch=matching.epoch,
                    internal_name=document_name,
                ),
            ),
            object_lifecycle_records=tuple(
                record
                for record in state.object_lifecycle_records
                if record.document_epoch is not matching.epoch
            ),
            object_tombstones=tuple(
                tombstone
                for tombstone in state.object_tombstones
                if tombstone.document_epoch is not matching.epoch
            ),
            object_recreate_candidates=tuple(
                candidate
                for candidate in state.object_recreate_candidates
                if candidate.document_epoch is not matching.epoch
            ),
            pending_object_create_epochs=tuple(
                epoch
                for epoch in state.pending_object_create_epochs
                if not any(
                    record.epoch is epoch and record.document_epoch is matching.epoch
                    for record in state.object_lifecycle_records
                )
            ),
            document_entries=tuple(
                entry
                for entry in state.document_entries
                if entry.lifecycle_epoch is not matching.epoch
            ),
            object_entries=tuple(
                entry
                for entry in state.object_entries
                if entry.document_lifecycle_epoch is not matching.epoch
            ),
            closed_document_names=(
                state.closed_document_names
                if document_name in state.closed_document_names
                else state.closed_document_names + (document_name,)
            ),
        )
        committed = self._coordinator.replace_if_current(state, next_state)
        if committed:
            clear_references(removed_refs)
        return committed

    def is_current(self, document: Any, epoch: object) -> bool:
        self.assert_owner_thread()
        state = self._coordinator.state
        return (
            state.active
            and state.document_lifecycle_available
            and any(
                record.state == LifecycleState.LIVE
                and record.epoch is epoch
                and record.document_ref() is document
                for record in state.document_lifecycle_records
            )
        )

    def probe_object(
        self,
        document: Any,
        document_handle: DocumentLifecycleHandle,
        object_proxy: Any,
    ) -> ObjectLifecycleHandle:
        self.assert_owner_thread()
        state = self._coordinator.state
        if not state.active or not state.object_lifecycle_available:
            raise DocumentLifecycleError("object_lifecycle_unavailable")
        if not self._document_handle_matches(state, document, document_handle):
            raise DocumentLifecycleError("object_lifecycle_unavailable")
        if any(
            tombstone.object_ref() is object_proxy for tombstone in state.object_tombstones
        ) or any(
            candidate.object_ref() is object_proxy for candidate in state.object_recreate_candidates
        ):
            self.fail_object_closed()
            raise DocumentLifecycleError("object_lifecycle_unavailable")
        object_name = self._internal_name(object_proxy)
        for record in state.object_lifecycle_records:
            if (
                record.state == LifecycleState.LIVE
                and record.object_ref() is object_proxy
                and record.document_ref() is document
                and record.document_epoch is document_handle.epoch
            ):
                return ObjectLifecycleHandle(
                    object_ref=record.object_ref,
                    document_ref=record.document_ref,
                    epoch=record.epoch,
                    document_epoch=record.document_epoch,
                    base_state=state,
                    provisional=False,
                )
            if (
                record.state == LifecycleState.LIVE
                and record.document_epoch is document_handle.epoch
                and record.internal_name_at_registration == object_name
            ):
                self.fail_object_closed()
                raise DocumentLifecycleError("object_lifecycle_unavailable")
        if any(
            tombstone.document_epoch is document_handle.epoch
            and tombstone.internal_name_at_deletion == object_name
            for tombstone in state.object_tombstones
        ):
            raise DocumentLifecycleError("object_lifecycle_unavailable")
        provisional_count = sum(
            1
            for record in state.object_lifecycle_records
            if record.state == LifecycleState.PROVISIONAL
        )
        if provisional_count >= MAX_OBJECTS_PER_RESPONSE:
            self.fail_object_closed()
            raise DocumentLifecycleError("object_lifecycle_unavailable")
        object_ref = self._make_reference(object_proxy, state, object_reference=True)
        return ObjectLifecycleHandle(
            object_ref=object_ref,
            document_ref=document_handle.document_ref,
            epoch=object(),
            document_epoch=document_handle.epoch,
            base_state=state,
            provisional=True,
        )

    def object_is_current(
        self,
        document: Any,
        object_proxy: Any,
        handle: ObjectLifecycleHandle,
    ) -> bool:
        self.assert_owner_thread()
        state = self._coordinator.state
        if not state.active or not state.object_lifecycle_available:
            return False
        if handle.object_ref() is not object_proxy or handle.document_ref() is not document:
            return False
        if handle.provisional:
            return self._document_epoch_current(
                state,
                document,
                handle.document_epoch,
            ) or (
                state is handle.base_state
                and not any(
                    record.state == LifecycleState.LIVE and record.document_ref() is document
                    for record in state.document_lifecycle_records
                )
            )
        return any(
            record.state == LifecycleState.LIVE
            and record.epoch is handle.epoch
            and record.document_epoch is handle.document_epoch
            and record.object_ref() is object_proxy
            and record.document_ref() is document
            for record in state.object_lifecycle_records
        )

    def register_object_live(
        self,
        object_proxy: Any,
        document: Any,
        *,
        awaiting_create_confirmation: bool = False,
    ) -> bool:
        self.assert_owner_thread()
        state = self._coordinator.state
        if not state.active or not state.object_lifecycle_available:
            return False
        if any(
            tombstone.object_ref() is object_proxy for tombstone in state.object_tombstones
        ) or any(
            candidate.object_ref() is object_proxy for candidate in state.object_recreate_candidates
        ):
            self.fail_object_closed()
            return False
        object_name = self._internal_name(object_proxy)
        matching_records = [
            record
            for record in state.object_lifecycle_records
            if record.state == LifecycleState.LIVE and record.object_ref() is object_proxy
        ]
        if matching_records:
            self.fail_object_closed()
            return False
        document_record = next(
            (
                record
                for record in state.document_lifecycle_records
                if record.state == LifecycleState.LIVE and record.document_ref() is document
            ),
            None,
        )
        if document_record is None:
            if (
                state.closed_document_names
                and self._internal_name(document) in state.closed_document_names
            ):
                self.fail_object_closed()
                return False
            try:
                self.register_live(document)
            except DocumentLifecycleError:
                self.fail_object_closed()
                return False
            state = self._coordinator.state
            document_record = next(
                (
                    record
                    for record in state.document_lifecycle_records
                    if record.state == LifecycleState.LIVE and record.document_ref() is document
                ),
                None,
            )
        if document_record is not None:
            same_name_records = [
                record
                for record in state.object_lifecycle_records
                if record.state == LifecycleState.LIVE
                and record.document_epoch is document_record.epoch
                and record.internal_name_at_registration == object_name
            ]
            if same_name_records:
                self.fail_object_closed()
                return False
            matching_tombstones = [
                tombstone
                for tombstone in state.object_tombstones
                if tombstone.document_epoch is document_record.epoch
                and tombstone.internal_name_at_deletion == object_name
            ]
            if matching_tombstones:
                self.fail_object_closed()
                return False
        if document_record is None or len(state.object_lifecycle_records) >= (
            MAX_DOCUMENT_OBJECT_COUNT
        ):
            self.fail_object_closed()
            return False
        try:
            object_ref = self._make_reference(object_proxy, state, object_reference=True)
        except DocumentLifecycleError:
            self.fail_object_closed()
            return False
        object_epoch = object()
        next_state = replace(
            state,
            revision=state.revision + 1,
            object_lifecycle_records=state.object_lifecycle_records
            + (
                ObjectLifecycleRecord(
                    object_ref=object_ref,
                    document_ref=document_record.document_ref,
                    epoch=object_epoch,
                    document_epoch=document_record.epoch,
                    internal_name_at_registration=object_name,
                    state=LifecycleState.LIVE,
                ),
            ),
            pending_object_create_epochs=(
                state.pending_object_create_epochs + (object_epoch,)
                if awaiting_create_confirmation
                else state.pending_object_create_epochs
            ),
            object_event_sequence=state.object_event_sequence + 1,
        )
        if not self._coordinator.replace_if_current(state, next_state):
            self._discard_unused_reference(object_ref)
            self.fail_object_closed()
            return False
        return True

    def register_created_object(
        self,
        object_proxy: Any,
        document: Any,
        *,
        current_membership_proven: bool,
    ) -> bool:
        self.assert_owner_thread()
        state = self._coordinator.state
        if (
            not state.active
            or not state.object_lifecycle_available
            or not current_membership_proven
        ):
            self.fail_object_closed()
            return False
        if any(tombstone.object_ref() is object_proxy for tombstone in state.object_tombstones):
            self.fail_object_closed()
            return False
        matching = [
            record
            for record in state.object_lifecycle_records
            if record.state == LifecycleState.LIVE and record.object_ref() is object_proxy
        ]
        if not matching:
            document_record = next(
                (
                    record
                    for record in state.document_lifecycle_records
                    if record.state == LifecycleState.LIVE and record.document_ref() is document
                ),
                None,
            )
            object_name = self._internal_name(object_proxy)
            matching_tombstones = [
                tombstone
                for tombstone in state.object_tombstones
                if document_record is not None
                and tombstone.pending_recreate
                and tombstone.document_epoch is document_record.epoch
                and tombstone.internal_name_at_deletion == object_name
            ]
            if not matching_tombstones:
                if any(
                    candidate.object_ref() is object_proxy
                    or (
                        candidate.document_ref() is document
                        and candidate.internal_name == object_name
                    )
                    for candidate in state.object_recreate_candidates
                ):
                    self.fail_object_closed()
                    return False
                return self.register_object_live(object_proxy, document)
            matching_candidates = [
                candidate
                for candidate in state.object_recreate_candidates
                if candidate.object_ref() is object_proxy
                and candidate.document_ref() is document
                and candidate.document_epoch is matching_tombstones[0].document_epoch
                and candidate.tombstone_epoch is matching_tombstones[0].epoch
                and candidate.internal_name == object_name
            ]
            if (
                len(matching_tombstones) != 1
                or len(matching_candidates) != 1
                or matching_tombstones[0].object_ref() is object_proxy
                or len(state.object_lifecycle_records) >= MAX_DOCUMENT_OBJECT_COUNT
            ):
                self.fail_object_closed()
                return False
            tombstone = matching_tombstones[0]
            candidate = matching_candidates[0]
            next_state = replace(
                state,
                revision=state.revision + 1,
                object_lifecycle_records=state.object_lifecycle_records
                + (
                    ObjectLifecycleRecord(
                        object_ref=candidate.object_ref,
                        document_ref=candidate.document_ref,
                        epoch=candidate.epoch,
                        document_epoch=candidate.document_epoch,
                        internal_name_at_registration=candidate.internal_name,
                        state=LifecycleState.LIVE,
                    ),
                ),
                object_tombstones=tuple(
                    (replace(item, pending_recreate=False) if item is tombstone else item)
                    for item in state.object_tombstones
                ),
                object_recreate_candidates=tuple(
                    item for item in state.object_recreate_candidates if item is not candidate
                ),
                object_event_sequence=state.object_event_sequence + 1,
            )
            if not self._coordinator.replace_if_current(state, next_state):
                self.fail_object_closed()
                return False
            return True
        if len(matching) != 1:
            self.fail_object_closed()
            return False
        record = matching[0]
        if (
            record.document_ref() is not document
            or record.epoch not in state.pending_object_create_epochs
            or not self._document_epoch_current(state, document, record.document_epoch)
        ):
            self.fail_object_closed()
            return False
        next_state = replace(
            state,
            revision=state.revision + 1,
            pending_object_create_epochs=tuple(
                epoch for epoch in state.pending_object_create_epochs if epoch is not record.epoch
            ),
            object_event_sequence=state.object_event_sequence + 1,
        )
        if not self._coordinator.replace_if_current(state, next_state):
            self.fail_object_closed()
            return False
        return True

    def mark_object_deleted(self, object_proxy: Any) -> bool:
        if threading.get_ident() != self._owner_thread_id:
            self.fail_object_closed()
            return False
        state = self._coordinator.state
        if not state.active:
            return False
        matching = [
            record
            for record in state.object_lifecycle_records
            if record.state == LifecycleState.LIVE and record.object_ref() is object_proxy
        ]
        if len(matching) != 1:
            self.fail_object_closed()
            return False
        record = matching[0]
        if len(state.object_tombstones) >= MAX_DOCUMENT_OBJECT_COUNT:
            self.fail_object_closed()
            return False
        tombstones = state.object_tombstones + (
            ObjectTombstone(
                object_ref=record.object_ref,
                epoch=record.epoch,
                document_epoch=record.document_epoch,
                internal_name_at_deletion=record.internal_name_at_registration,
                event_sequence=state.object_event_sequence + 1,
                pending_recreate=True,
            ),
        )
        next_state = replace(
            state,
            revision=state.revision + 1,
            object_lifecycle_records=tuple(
                item for item in state.object_lifecycle_records if item is not record
            ),
            pending_object_create_epochs=tuple(
                epoch for epoch in state.pending_object_create_epochs if epoch is not record.epoch
            ),
            object_entries=tuple(
                entry
                for entry in state.object_entries
                if entry.object_lifecycle_epoch is not record.epoch
            ),
            object_tombstones=tombstones,
            object_event_sequence=state.object_event_sequence + 1,
        )
        if not self._coordinator.replace_if_current(state, next_state):
            self.fail_object_closed()
            return False
        return True

    def mark_object_changed(
        self,
        object_proxy: Any,
        property_name: Any,
        *,
        current_membership_proven: bool | None = False,
    ) -> None:
        if threading.get_ident() != self._owner_thread_id:
            self.fail_object_closed()
            return
        state = self._coordinator.state
        exact_tombstones = [
            tombstone
            for tombstone in state.object_tombstones
            if tombstone.object_ref() is object_proxy
        ]
        if len(exact_tombstones) == 1 and exact_tombstones[0].pending_recreate:
            # FreeCAD can emit terminal change notifications while a deleted
            # proxy still appears in document membership. The exact retained
            # tombstone is authoritative: this callback cannot restore a live
            # lifecycle record or identity, and every later read/create path
            # still rejects the tombstoned proxy.
            return
        if exact_tombstones or current_membership_proven is not True:
            self.fail_object_closed()
            return
        exact_candidates = [
            candidate
            for candidate in state.object_recreate_candidates
            if candidate.object_ref() is object_proxy
        ]
        matching = [
            record
            for record in state.object_lifecycle_records
            if record.state == LifecycleState.LIVE and record.object_ref() is object_proxy
        ]
        if not matching:
            try:
                document = object_proxy.Document
                object_name = self._internal_name(object_proxy)
                if exact_candidates:
                    candidate = exact_candidates[0]
                    if (
                        len(exact_candidates) != 1
                        or candidate.document_ref() is not document
                        or candidate.internal_name != object_name
                        or not any(
                            tombstone.epoch is candidate.tombstone_epoch
                            and tombstone.document_epoch is candidate.document_epoch
                            and tombstone.internal_name_at_deletion == candidate.internal_name
                            and tombstone.object_ref() is not object_proxy
                            for tombstone in state.object_tombstones
                        )
                    ):
                        self.fail_object_closed()
                        return
                    next_state = replace(
                        state,
                        revision=state.revision + 1,
                        object_event_sequence=state.object_event_sequence + 1,
                    )
                    if not self._coordinator.replace_if_current(state, next_state):
                        self.fail_object_closed()
                    return
                document_record = next(
                    (
                        record
                        for record in state.document_lifecycle_records
                        if record.state == LifecycleState.LIVE and record.document_ref() is document
                    ),
                    None,
                )
                matching_tombstones = [
                    tombstone
                    for tombstone in state.object_tombstones
                    if document_record is not None
                    and tombstone.pending_recreate
                    and tombstone.document_epoch is document_record.epoch
                    and tombstone.internal_name_at_deletion == object_name
                ]
                if matching_tombstones:
                    if (
                        document_record is None
                        or len(matching_tombstones) != 1
                        or matching_tombstones[0].object_ref() is object_proxy
                    ):
                        self.fail_object_closed()
                        return
                    tombstone = matching_tombstones[0]
                    existing_candidates = [
                        candidate
                        for candidate in state.object_recreate_candidates
                        if candidate.document_epoch is tombstone.document_epoch
                        and candidate.internal_name == object_name
                    ]
                    if existing_candidates:
                        if (
                            len(existing_candidates) != 1
                            or existing_candidates[0].object_ref() is not object_proxy
                            or existing_candidates[0].document_ref() is not document
                            or existing_candidates[0].tombstone_epoch is not tombstone.epoch
                        ):
                            self.fail_object_closed()
                            return
                        next_state = replace(
                            state,
                            revision=state.revision + 1,
                            object_event_sequence=state.object_event_sequence + 1,
                        )
                        if not self._coordinator.replace_if_current(state, next_state):
                            self.fail_object_closed()
                        return
                    if len(state.object_recreate_candidates) >= MAX_DOCUMENT_OBJECT_COUNT:
                        self.fail_object_closed()
                        return
                    candidate_ref = self._make_reference(
                        object_proxy,
                        state,
                        object_reference=True,
                    )
                    next_state = replace(
                        state,
                        revision=state.revision + 1,
                        object_recreate_candidates=state.object_recreate_candidates
                        + (
                            ObjectRecreateCandidate(
                                object_ref=candidate_ref,
                                document_ref=document_record.document_ref,
                                epoch=object(),
                                document_epoch=tombstone.document_epoch,
                                tombstone_epoch=tombstone.epoch,
                                internal_name=object_name,
                            ),
                        ),
                        object_event_sequence=state.object_event_sequence + 1,
                    )
                    if not self._coordinator.replace_if_current(state, next_state):
                        self._discard_unused_reference(candidate_ref)
                        self.fail_object_closed()
                    return
                if document is None or not self.register_object_live(
                    object_proxy,
                    document,
                    awaiting_create_confirmation=True,
                ):
                    self.fail_object_closed()
                    return
            except Exception:
                self.fail_object_closed()
                return
            state = self._coordinator.state
            matching = [
                record
                for record in state.object_lifecycle_records
                if record.state == LifecycleState.LIVE and record.object_ref() is object_proxy
            ]
        if len(matching) != 1:
            self.fail_object_closed()
            return
        record = matching[0]
        object_entries = state.object_entries
        object_records = state.object_lifecycle_records
        if property_name == "Name":
            current_name = self._internal_name(object_proxy)
            if (
                any(
                    item is not record
                    and item.state == LifecycleState.LIVE
                    and item.document_epoch is record.document_epoch
                    and item.internal_name_at_registration == current_name
                    for item in state.object_lifecycle_records
                )
                or any(
                    tombstone.document_epoch is record.document_epoch
                    and tombstone.internal_name_at_deletion == current_name
                    for tombstone in state.object_tombstones
                )
                or any(
                    candidate.document_epoch is record.document_epoch
                    and candidate.internal_name == current_name
                    for candidate in state.object_recreate_candidates
                )
            ):
                self.fail_object_closed()
                return
            object_entries = tuple(
                entry
                for entry in object_entries
                if entry.object_lifecycle_epoch is not record.epoch
            )
            object_records = tuple(
                (
                    replace(
                        item,
                        internal_name_at_registration=current_name,
                    )
                    if item is record
                    else item
                )
                for item in state.object_lifecycle_records
            )
        next_state = replace(
            state,
            revision=state.revision + 1,
            object_lifecycle_records=object_records,
            object_entries=object_entries,
            object_event_sequence=state.object_event_sequence + 1,
        )
        if not self._coordinator.replace_if_current(state, next_state):
            self.fail_object_closed()

    def fail_document_closed(self) -> None:
        self._coordinator.fail_capabilities(document=True, objects=True)

    def fail_object_closed(self) -> None:
        self._coordinator.fail_capabilities(document=False, objects=True)

    def fail_closed(self) -> None:
        self.fail_document_closed()

    def clear(self) -> None:
        self.assert_owner_thread()
        self._coordinator.clear()

    @staticmethod
    def _internal_name(value: Any) -> str:
        name = value.Name
        if not isinstance(name, str) or not name or len(name) > MAX_INTERNAL_NAME_LENGTH:
            raise DocumentLifecycleError("object_lifecycle_unavailable")
        return name

    def _make_reference(
        self,
        value: Any,
        state: BridgeGenerationState,
        *,
        object_reference: bool,
    ) -> Callable[[], Any | None]:
        try:
            reference: Callable[[], Any | None] = weakref.ref(value)
        except TypeError:
            if not state.observer_backed:
                raise DocumentLifecycleError("identity_generation_failed") from None
            reference = (
                _StrongObjectReference(value)
                if object_reference
                else _StrongDocumentReference(value)
            )
        except Exception as exc:
            raise DocumentLifecycleError("identity_generation_failed") from exc
        if reference() is not value:
            raise DocumentLifecycleError("identity_generation_failed")
        return reference

    @staticmethod
    def _discard_unused_reference(reference: Callable[[], Any | None]) -> None:
        clear = getattr(reference, "clear", None)
        if callable(clear):
            clear()

    @staticmethod
    def _document_epoch_current(
        state: BridgeGenerationState,
        document: Any,
        epoch: object,
    ) -> bool:
        return any(
            record.state == LifecycleState.LIVE
            and record.epoch is epoch
            and record.document_ref() is document
            for record in state.document_lifecycle_records
        )

    def _document_handle_matches(
        self,
        state: BridgeGenerationState,
        document: Any,
        handle: DocumentLifecycleHandle,
    ) -> bool:
        if handle.document_ref() is not document:
            return False
        if self._document_epoch_current(state, document, handle.epoch):
            return True
        return handle.base_state is state and not any(
            record.document_ref() is document for record in state.document_lifecycle_records
        )


FreeCADLifecycleTracker = DocumentLifecycleTracker


class FreeCADLifecycleObserverBinding:
    """Attach one combined tracker to FreeCAD's document-observer surface."""

    def __init__(self, freecad_module: Any, tracker: DocumentLifecycleTracker) -> None:
        self._freecad_module = freecad_module
        self._tracker = tracker
        self._observer = _FreeCADLifecycleObserver(freecad_module, tracker)
        self._attached = False

    @property
    def is_attached(self) -> bool:
        return self._attached

    def attach(self) -> bool:
        self._tracker.assert_owner_thread()
        add_observer = getattr(self._freecad_module, "addDocumentObserver", None)
        remove_observer = getattr(self._freecad_module, "removeDocumentObserver", None)
        if not callable(add_observer) or not callable(remove_observer):
            self._tracker.fail_closed()
            return False
        observer_added = False
        try:
            add_observer(self._observer)
            observer_added = True
            self._tracker.activate(observer_backed=True, object_backed=True)
        except Exception:
            if observer_added:
                try:
                    remove_observer(self._observer)
                except Exception:
                    pass
            self._tracker.fail_closed()
            return False
        self._observer.enable()
        self._attached = True
        return True

    def detach(self) -> None:
        self._tracker.assert_owner_thread()
        self._observer.disable()
        if not self._attached:
            self._tracker.fail_closed()
            return
        remove_observer = getattr(self._freecad_module, "removeDocumentObserver", None)
        try:
            if callable(remove_observer):
                remove_observer(self._observer)
        except Exception:
            pass
        finally:
            self._attached = False
            self._tracker.fail_closed()


FreeCADDocumentObserverBinding = FreeCADLifecycleObserverBinding


class _FreeCADLifecycleObserver:
    def __init__(
        self,
        freecad_module: Any,
        tracker: DocumentLifecycleTracker,
    ) -> None:
        self._freecad_module = freecad_module
        self._tracker = tracker
        self._enabled = False

    def enable(self) -> None:
        self._enabled = True

    def disable(self) -> None:
        self._enabled = False

    def slotCreatedDocument(self, document: Any) -> None:  # noqa: N802
        if not self._enabled:
            return
        if not self._tracker.is_owner_thread():
            self._tracker.fail_document_closed()
            return
        try:
            self._tracker.register_created_document(
                document,
                current_membership_proven=self._is_current_document(document),
            )
        except Exception:
            self._tracker.fail_document_closed()

    def slotCreatedObject(self, object_proxy: Any) -> None:  # noqa: N802
        if not self._enabled:
            return
        if not self._tracker.is_owner_thread():
            self._tracker.fail_object_closed()
            return
        try:
            document = object_proxy.Document
            self._tracker.register_created_object(
                object_proxy,
                document,
                current_membership_proven=self._is_current_member(
                    object_proxy,
                    document,
                ),
            )
        except Exception:
            self._tracker.fail_object_closed()

    def slotDeletedObject(self, object_proxy: Any) -> None:  # noqa: N802
        if self._enabled:
            self._tracker.mark_object_deleted(object_proxy)

    def slotChangedObject(self, object_proxy: Any, property_name: Any) -> None:  # noqa: N802
        if not self._enabled:
            return
        if not self._tracker.is_owner_thread():
            self._tracker.fail_object_closed()
            return
        if self._tracker.is_exact_pending_deleted_object(object_proxy):
            return
        try:
            document = object_proxy.Document
        except Exception:
            self._tracker.fail_object_closed()
            return
        try:
            current_membership_proven = self._current_membership_status(object_proxy, document)
        except Exception:
            self._tracker.fail_object_closed()
            return
        try:
            self._tracker.mark_object_changed(
                object_proxy,
                property_name,
                current_membership_proven=current_membership_proven,
            )
        except Exception:
            self._tracker.fail_object_closed()

    def slotDeletedDocument(self, document: Any) -> None:  # noqa: N802
        if not self._enabled:
            return
        try:
            self._tracker.mark_document_closed(document)
        except Exception:
            self._tracker.fail_document_closed()

    def _is_current_member(self, object_proxy: Any, document: Any) -> bool:
        return self._current_membership_status(object_proxy, document) is True

    def _current_membership_status(
        self,
        object_proxy: Any,
        document: Any,
    ) -> bool | None:
        if document is None:
            return None
        try:
            get_object = getattr(document, "getObject", None)
            if not callable(get_object):
                return None
            name = object_proxy.Name
            if not self._is_current_document(document) or not isinstance(name, str) or not name:
                return None
            return get_object(name) is object_proxy
        except Exception:
            return None

    def _is_current_document(self, document: Any) -> bool:
        list_documents = getattr(self._freecad_module, "listDocuments", None)
        if not callable(list_documents):
            return False
        try:
            documents = list_documents()
            return isinstance(documents, dict) and any(
                candidate is document for candidate in documents.values()
            )
        except Exception:
            return False
