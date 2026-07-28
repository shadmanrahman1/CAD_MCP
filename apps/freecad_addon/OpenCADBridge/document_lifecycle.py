"""Generation-owned FreeCAD document and object lifecycle tracking."""

from __future__ import annotations

import threading
import weakref
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

from opencad_protocol.limits import MAX_DOCUMENT_OBJECT_COUNT, MAX_OBJECTS_PER_RESPONSE

try:
    from .generation_state import (
        BridgeGenerationState,
        BridgeGenerationStateCoordinator,
        DocumentLifecycleRecord,
        LifecycleState,
        ObjectLifecycleRecord,
        ObjectTombstone,
        clear_references,
    )
except ImportError:  # Staged FreeCAD add-on imports modules from its root directory.
    from generation_state import (  # type: ignore
        BridgeGenerationState,
        BridgeGenerationStateCoordinator,
        DocumentLifecycleRecord,
        LifecycleState,
        ObjectLifecycleRecord,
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
        document_ref = self._make_reference(document, state, object_reference=False)
        for record in state.document_lifecycle_records:
            if record.state == LifecycleState.LIVE and record.document_ref() is document:
                self._discard_unused_reference(document_ref)
                return DocumentLifecycleHandle(record.document_ref, record.epoch, state)
        return DocumentLifecycleHandle(document_ref, object(), state)

    def commit_live(self, document: Any, handle: DocumentLifecycleHandle) -> bool:
        self.assert_owner_thread()
        if handle.document_ref() is not document:
            return False
        base = self._coordinator.state
        if not base.active or not base.document_lifecycle_available:
            return False
        for record in base.document_lifecycle_records:
            if record.state == LifecycleState.LIVE and record.document_ref() is document:
                return record.epoch is handle.epoch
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

    def mark_document_closed(self, document: Any) -> bool:
        state = self._coordinator.state
        if not state.active:
            return False
        self.assert_owner_thread()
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
        removed_refs: list[Callable[[], Any | None]] = [matching.document_ref]
        removed_refs.extend(
            record.object_ref
            for record in state.object_lifecycle_records
            if record.document_epoch is matching.epoch
        )
        next_state = replace(
            state,
            revision=state.revision + 1,
            document_lifecycle_records=tuple(
                (replace(record, state=LifecycleState.DEAD) if record is matching else record)
                for record in state.document_lifecycle_records
            ),
            object_lifecycle_records=tuple(
                record
                for record in state.object_lifecycle_records
                if record.document_epoch is not matching.epoch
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
        object_ref = self._make_reference(object_proxy, state, object_reference=True)
        for record in state.object_lifecycle_records:
            if (
                record.state == LifecycleState.LIVE
                and record.object_ref() is object_proxy
                and record.document_ref() is document
                and record.document_epoch is document_handle.epoch
            ):
                self._discard_unused_reference(object_ref)
                return ObjectLifecycleHandle(
                    object_ref=record.object_ref,
                    document_ref=record.document_ref,
                    epoch=record.epoch,
                    document_epoch=record.document_epoch,
                    base_state=state,
                    provisional=False,
                )
        provisional_count = sum(
            1
            for record in state.object_lifecycle_records
            if record.state == LifecycleState.PROVISIONAL
        )
        if provisional_count >= MAX_OBJECTS_PER_RESPONSE:
            self.fail_object_closed()
            raise DocumentLifecycleError("object_lifecycle_unavailable")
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

    def register_object_live(self, object_proxy: Any, document: Any) -> bool:
        self.assert_owner_thread()
        state = self._coordinator.state
        if not state.active or not state.object_lifecycle_available:
            return False
        if any(
            record.state == LifecycleState.LIVE and record.object_ref() is object_proxy
            for record in state.object_lifecycle_records
        ):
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
        next_state = replace(
            state,
            revision=state.revision + 1,
            object_lifecycle_records=state.object_lifecycle_records
            + (
                ObjectLifecycleRecord(
                    object_ref=object_ref,
                    document_ref=document_record.document_ref,
                    epoch=object(),
                    document_epoch=document_record.epoch,
                    state=LifecycleState.LIVE,
                ),
            ),
            object_event_sequence=state.object_event_sequence + 1,
        )
        if not self._coordinator.replace_if_current(state, next_state):
            self._discard_unused_reference(object_ref)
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
        tombstones = state.object_tombstones + (
            ObjectTombstone(
                epoch=record.epoch,
                event_sequence=state.object_event_sequence + 1,
            ),
        )
        tombstones = tombstones[-MAX_OBJECTS_PER_RESPONSE:]
        next_state = replace(
            state,
            revision=state.revision + 1,
            object_lifecycle_records=tuple(
                item for item in state.object_lifecycle_records if item is not record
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
        clear_references([record.object_ref])
        return True

    def mark_object_changed(self, object_proxy: Any, property_name: Any) -> None:
        if threading.get_ident() != self._owner_thread_id:
            self.fail_object_closed()
            return
        if property_name != "Name":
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
        next_state = replace(
            state,
            revision=state.revision + 1,
            object_entries=tuple(
                entry
                for entry in state.object_entries
                if entry.object_lifecycle_epoch is not record.epoch
            ),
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
        self._observer = _FreeCADLifecycleObserver(tracker)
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
    def __init__(self, tracker: DocumentLifecycleTracker) -> None:
        self._tracker = tracker
        self._enabled = False

    def enable(self) -> None:
        self._enabled = True

    def disable(self) -> None:
        self._enabled = False

    def slotCreatedObject(self, object_proxy: Any) -> None:  # noqa: N802
        if not self._enabled:
            return
        if not self._tracker.is_owner_thread():
            self._tracker.fail_object_closed()
            return
        try:
            document = object_proxy.Document
            self._tracker.register_object_live(object_proxy, document)
        except Exception:
            self._tracker.fail_object_closed()

    def slotDeletedObject(self, object_proxy: Any) -> None:  # noqa: N802
        if self._enabled:
            self._tracker.mark_object_deleted(object_proxy)

    def slotChangedObject(self, object_proxy: Any, property_name: Any) -> None:  # noqa: N802
        if self._enabled:
            self._tracker.mark_object_changed(object_proxy, property_name)

    def slotDeletedDocument(self, document: Any) -> None:  # noqa: N802
        if not self._enabled:
            return
        try:
            self._tracker.mark_document_closed(document)
        except Exception:
            self._tracker.fail_document_closed()
