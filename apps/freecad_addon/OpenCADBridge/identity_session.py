"""Prepared in-memory identity ownership for one active bridge generation."""

from __future__ import annotations

import base64
import secrets
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Any, TypeVar

from opencad_protocol.identity import (
    DocumentSessionId,
    IdentitySessionId,
    InspectionSnapshotId,
    ObjectSessionId,
)
from opencad_protocol.limits import MAX_DOCUMENT_OBJECT_COUNT

try:
    from .document_lifecycle import (
        DocumentLifecycleError,
        DocumentLifecycleHandle,
        DocumentLifecycleTracker,
        ObjectLifecycleHandle,
    )
    from .generation_state import (
        BridgeGenerationState,
        BridgeGenerationStateCoordinator,
        DocumentIdentityEntry,
        DocumentLifecycleRecord,
        LifecycleState,
        ObjectIdentityEntry,
        ObjectLifecycleRecord,
        clear_references,
    )
except ImportError:  # Staged FreeCAD add-on imports modules from its root directory.
    from document_lifecycle import (  # type: ignore
        DocumentLifecycleError,
        DocumentLifecycleHandle,
        DocumentLifecycleTracker,
        ObjectLifecycleHandle,
    )
    from generation_state import (  # type: ignore
        BridgeGenerationState,
        BridgeGenerationStateCoordinator,
        DocumentIdentityEntry,
        DocumentLifecycleRecord,
        LifecycleState,
        ObjectIdentityEntry,
        ObjectLifecycleRecord,
        clear_references,
    )

_SessionId = TypeVar(
    "_SessionId",
    DocumentSessionId,
    IdentitySessionId,
    InspectionSnapshotId,
    ObjectSessionId,
)

_DocumentEntry = DocumentIdentityEntry
_ObjectEntry = ObjectIdentityEntry


class IdentitySessionError(RuntimeError):
    """Stable internal identity failure that is safe to classify by code."""

    def __init__(self, message_code: str) -> None:
        super().__init__(message_code)
        self.message_code = message_code


@dataclass(frozen=True)
class PreparedIdentityBatch:
    coordinator: BridgeGenerationStateCoordinator
    base_state: BridgeGenerationState
    next_state: BridgeGenerationState
    document_id: DocumentSessionId
    snapshot_id: InspectionSnapshotId
    identity_session_id: IdentitySessionId
    discard_references: tuple[Callable[[], Any | None], ...] = ()
    success_release_references: tuple[Callable[[], Any | None], ...] = ()

    def discard(self) -> None:
        clear_references(self.discard_references)

    def release_after_commit(self) -> None:
        clear_references(self.success_release_references)


@dataclass(frozen=True)
class PreparedObjectIdentity:
    object_id: ObjectSessionId
    object_proxy: Any
    internal_name: str
    lifecycle: ObjectLifecycleHandle
    is_new: bool
    retire_existing: bool


@dataclass(frozen=True)
class ResolvedObjectIdentity:
    """Private proof that an opaque object ID names one current live proxy."""

    object_id: ObjectSessionId
    document_id: DocumentSessionId
    identity_session_id: IdentitySessionId
    internal_name: str
    document: Any
    object_proxy: Any
    document_lifecycle: DocumentLifecycleHandle
    object_lifecycle: ObjectLifecycleHandle
    base_state: BridgeGenerationState


@dataclass(frozen=True)
class PreparedObjectBatch:
    coordinator: BridgeGenerationStateCoordinator
    base_state: BridgeGenerationState
    document_id: DocumentSessionId
    snapshot_id: InspectionSnapshotId
    identity_session_id: IdentitySessionId
    document: Any
    document_lifecycle: DocumentLifecycleHandle
    objects: tuple[PreparedObjectIdentity, ...]
    document_id_is_new: bool

    def select_prefix(self, count: int) -> PreparedIdentityBatch:
        if not (0 <= count <= len(self.objects)):
            raise IdentitySessionError("identity_generation_failed")
        selected = self.objects[:count]
        base = self.base_state

        document_records = tuple(
            record
            for record in base.document_lifecycle_records
            if record.document_ref() is not None
        )
        if not any(
            record.state == LifecycleState.LIVE
            and record.epoch is self.document_lifecycle.epoch
            and record.document_ref() is self.document
            for record in document_records
        ):
            document_records += (
                DocumentLifecycleRecord(
                    document_ref=self.document_lifecycle.document_ref,
                    epoch=self.document_lifecycle.epoch,
                    state=LifecycleState.LIVE,
                ),
            )

        document_entries = tuple(
            entry
            for entry in base.document_entries
            if entry.document_ref() is not None
            and _document_epoch_is_live(base, entry.document_ref, entry.lifecycle_epoch)
        )
        if self.document_id_is_new:
            document_entries = tuple(
                entry for entry in document_entries if entry.document_ref() is not self.document
            ) + (
                _DocumentEntry(
                    document_id=self.document_id,
                    document_ref=self.document_lifecycle.document_ref,
                    lifecycle_epoch=self.document_lifecycle.epoch,
                    generation_marker=base.generation_marker,
                ),
            )

        selected_proxies = tuple(item.object_proxy for item in selected)
        retired_proxies = tuple(item.object_proxy for item in self.objects if item.retire_existing)
        object_records = tuple(
            record for record in base.object_lifecycle_records if record.object_ref() is not None
        )
        additional_records = tuple(
            item
            for item in selected
            if not any(
                record.state == LifecycleState.LIVE
                and record.epoch is item.lifecycle.epoch
                and record.object_ref() is item.object_proxy
                for record in object_records
            )
        )
        if len(object_records) + len(additional_records) > MAX_DOCUMENT_OBJECT_COUNT:
            self.coordinator.fail_capabilities(document=False, objects=True)
            raise IdentitySessionError("object_lifecycle_unavailable")
        for item in additional_records:
            object_records += (
                ObjectLifecycleRecord(
                    object_ref=item.lifecycle.object_ref,
                    document_ref=item.lifecycle.document_ref,
                    epoch=item.lifecycle.epoch,
                    document_epoch=item.lifecycle.document_epoch,
                    internal_name_at_registration=item.internal_name,
                    state=LifecycleState.LIVE,
                ),
            )

        object_entries = tuple(
            entry
            for entry in base.object_entries
            if entry.object_ref() is not None
            and not any(entry.object_ref() is proxy for proxy in selected_proxies)
            and not any(entry.object_ref() is proxy for proxy in retired_proxies)
        )
        for item in selected:
            matching = next(
                (
                    entry
                    for entry in base.object_entries
                    if entry.object_ref() is item.object_proxy
                    and entry.object_lifecycle_epoch is item.lifecycle.epoch
                    and entry.document_lifecycle_epoch is item.lifecycle.document_epoch
                    and entry.internal_name_at_assignment == item.internal_name
                    and entry.generation_marker is base.generation_marker
                ),
                None,
            )
            if matching is not None and not item.is_new:
                object_entries += (matching,)
            else:
                object_entries += (
                    _ObjectEntry(
                        object_id=item.object_id,
                        document_id=self.document_id,
                        object_ref=item.lifecycle.object_ref,
                        object_lifecycle_epoch=item.lifecycle.epoch,
                        document_lifecycle_epoch=item.lifecycle.document_epoch,
                        internal_name_at_assignment=item.internal_name,
                        generation_marker=base.generation_marker,
                    ),
                )

        new_ids = {str(self.snapshot_id)}
        if self.document_id_is_new:
            new_ids.add(str(self.document_id))
        new_ids.update(str(item.object_id) for item in selected if item.is_new)
        next_state = replace(
            base,
            revision=base.revision + 1,
            document_lifecycle_records=document_records,
            object_lifecycle_records=object_records,
            document_entries=document_entries,
            object_entries=object_entries,
            issued_ids=base.issued_ids | frozenset(new_ids),
        )
        all_provisional = tuple(
            item.lifecycle.object_ref for item in self.objects if item.lifecycle.provisional
        )
        selected_provisional = {
            id(item.lifecycle.object_ref) for item in selected if item.lifecycle.provisional
        }
        success_release = tuple(
            reference for reference in all_provisional if id(reference) not in selected_provisional
        )
        discard_refs = list(all_provisional)
        if not _document_epoch_is_live(
            base,
            self.document_lifecycle.document_ref,
            self.document_lifecycle.epoch,
        ):
            discard_refs.append(self.document_lifecycle.document_ref)
        return PreparedIdentityBatch(
            coordinator=self.coordinator,
            base_state=base,
            next_state=next_state,
            document_id=self.document_id,
            snapshot_id=self.snapshot_id,
            identity_session_id=self.identity_session_id,
            discard_references=tuple(discard_refs),
            success_release_references=success_release,
        )


class IdentitySession:
    """GUI-thread-owned identity facade over one generation coordinator."""

    def __init__(
        self,
        *,
        lifecycle_tracker: DocumentLifecycleTracker,
        random_bytes: Callable[[int], bytes] | None = None,
        owner_thread_id: int | None = None,
    ) -> None:
        self._random_bytes = random_bytes or secrets.token_bytes
        self._owner_thread_id = owner_thread_id or threading.get_ident()
        self._lifecycle_tracker = lifecycle_tracker
        self._coordinator = lifecycle_tracker.coordinator
        self.assert_owner_thread()
        identity_session_id = self._generate_candidate(IdentitySessionId, "ids_")
        try:
            self._coordinator.initialize_identity(identity_session_id)
        except RuntimeError as exc:
            raise IdentitySessionError("identity_generation_failed") from exc

    @property
    def identity_session_id(self) -> IdentitySessionId:
        value = self._coordinator.state.identity_session_id
        if value is None:
            raise IdentitySessionError("identity_session_unavailable")
        return value

    @property
    def generation_marker(self) -> object:
        return self._coordinator.state.generation_marker

    @property
    def is_active(self) -> bool:
        return self._coordinator.state.active

    @property
    def issued_id_count(self) -> int:
        return len(self._coordinator.state.issued_ids)

    @property
    def document_entry_count(self) -> int:
        return len(self._coordinator.state.document_entries)

    @property
    def object_entry_count(self) -> int:
        return len(self._coordinator.state.object_entries)

    def assert_owner_thread(self) -> None:
        if threading.get_ident() != self._owner_thread_id:
            raise IdentitySessionError("identity_thread_violation")

    def probe_live_document(self, document: Any) -> DocumentLifecycleHandle:
        self.assert_owner_thread()
        if not self.is_active:
            raise IdentitySessionError("identity_session_unavailable")
        try:
            return self._lifecycle_tracker.probe_live(document)
        except DocumentLifecycleError as exc:
            raise IdentitySessionError(exc.message_code) from exc

    def resolve_object_id(
        self,
        object_id: ObjectSessionId,
        active_document: Any,
    ) -> ResolvedObjectIdentity:
        """Resolve one opaque ID without generating IDs or changing lifecycle state."""

        self.assert_owner_thread()
        requested = ObjectSessionId.model_validate(object_id)
        state = self._coordinator.state
        if (
            not state.active
            or state.identity_session_id is None
            or not state.document_lifecycle_available
            or not state.object_lifecycle_available
        ):
            raise IdentitySessionError("stale_object_id")

        object_entries = tuple(
            entry
            for entry in state.object_entries
            if entry.object_id == requested and entry.generation_marker is state.generation_marker
        )
        if len(object_entries) != 1:
            raise IdentitySessionError("stale_object_id")
        entry = object_entries[0]
        object_proxy = entry.object_ref()
        if object_proxy is None:
            raise IdentitySessionError("stale_object_id")

        document_entries = tuple(
            candidate
            for candidate in state.document_entries
            if candidate.document_id == entry.document_id
            and candidate.generation_marker is state.generation_marker
        )
        if len(document_entries) != 1:
            raise IdentitySessionError("stale_object_id")
        document_entry = document_entries[0]
        document = document_entry.document_ref()
        if document is None or document is not active_document:
            raise IdentitySessionError("stale_object_id")
        if document_entry.lifecycle_epoch is not entry.document_lifecycle_epoch:
            raise IdentitySessionError("stale_object_id")

        document_records = tuple(
            record
            for record in state.document_lifecycle_records
            if record.state == LifecycleState.LIVE
            and record.epoch is entry.document_lifecycle_epoch
            and record.document_ref() is document
        )
        object_records = tuple(
            record
            for record in state.object_lifecycle_records
            if record.state == LifecycleState.LIVE
            and record.epoch is entry.object_lifecycle_epoch
            and record.document_epoch is entry.document_lifecycle_epoch
            and record.object_ref() is object_proxy
            and record.document_ref() is document
        )
        if len(document_records) != 1 or len(object_records) != 1:
            raise IdentitySessionError("stale_object_id")

        try:
            object_document = object_proxy.Document
            current_name = object_proxy.Name
            lookup = document.getObject
            members = document.Objects
        except Exception as exc:
            raise IdentitySessionError("stale_object_id") from exc
        if (
            object_document is not document
            or type(current_name) is not str
            or current_name != entry.internal_name_at_assignment
            or not callable(lookup)
        ):
            raise IdentitySessionError("stale_object_id")
        try:
            looked_up = lookup(entry.internal_name_at_assignment)
            membership_count = sum(1 for candidate in members if candidate is object_proxy)
        except Exception as exc:
            raise IdentitySessionError("stale_object_id") from exc
        if looked_up is not object_proxy or membership_count != 1:
            raise IdentitySessionError("stale_object_id")

        document_record = document_records[0]
        object_record = object_records[0]
        return ResolvedObjectIdentity(
            object_id=requested,
            document_id=entry.document_id,
            identity_session_id=state.identity_session_id,
            internal_name=entry.internal_name_at_assignment,
            document=document,
            object_proxy=object_proxy,
            document_lifecycle=DocumentLifecycleHandle(
                document_ref=document_record.document_ref,
                epoch=document_record.epoch,
                base_state=state,
            ),
            object_lifecycle=ObjectLifecycleHandle(
                object_ref=object_record.object_ref,
                document_ref=object_record.document_ref,
                epoch=object_record.epoch,
                document_epoch=object_record.document_epoch,
                base_state=state,
                provisional=False,
            ),
            base_state=state,
        )

    def prepare_document_snapshot(
        self,
        document: Any,
        live_documents: Sequence[Any],
        *,
        lifecycle: DocumentLifecycleHandle | None = None,
    ) -> PreparedIdentityBatch:
        self.assert_owner_thread()
        handle = lifecycle or self.probe_live_document(document)
        live_documents_tuple = tuple(live_documents)
        if not any(item is document for item in live_documents_tuple):
            raise IdentitySessionError("document_not_live")
        base = handle.base_state or self._coordinator.state
        if base is not self._coordinator.state or not base.active:
            raise IdentitySessionError("identity_generation_failed")
        identity_session_id = base.identity_session_id
        if identity_session_id is None:
            raise IdentitySessionError("identity_session_unavailable")
        matching = _matching_document_entry(
            base,
            document,
            handle,
            live_documents_tuple,
        )
        for _attempt in range(8):
            document_id = (
                matching.document_id
                if matching is not None
                else self._generate_candidate(DocumentSessionId, "doc_")
            )
            snapshot_id = self._generate_candidate(InspectionSnapshotId, "snap_")
            generated = {str(snapshot_id)}
            if matching is None:
                generated.add(str(document_id))
            if len(generated) != (2 if matching is None else 1):
                continue
            if generated & base.issued_ids:
                continue
            try:
                next_state = self._build_document_next_state(
                    base,
                    document,
                    handle,
                    live_documents_tuple,
                    document_id,
                    snapshot_id,
                    matching,
                )
            except Exception as exc:
                raise IdentitySessionError("identity_generation_failed") from exc
            discard_refs: tuple[Callable[[], Any | None], ...] = ()
            if not _document_epoch_is_live(base, handle.document_ref, handle.epoch):
                discard_refs = (handle.document_ref,)
            return PreparedIdentityBatch(
                coordinator=self._coordinator,
                base_state=base,
                next_state=next_state,
                document_id=document_id,
                snapshot_id=snapshot_id,
                identity_session_id=identity_session_id,
                discard_references=discard_refs,
            )
        raise IdentitySessionError("identity_generation_failed")

    def resolve_document_snapshot(
        self,
        document: Any,
        live_documents: Sequence[Any],
    ) -> tuple[DocumentSessionId, InspectionSnapshotId]:
        batch = self.prepare_document_snapshot(document, live_documents)
        if not self._coordinator.replace_if_current(batch.base_state, batch.next_state):
            batch.discard()
            raise IdentitySessionError("identity_generation_failed")
        batch.release_after_commit()
        return batch.document_id, batch.snapshot_id

    def prepare_object_snapshot(
        self,
        document: Any,
        document_lifecycle: DocumentLifecycleHandle,
        candidates: Sequence[tuple[Any, ObjectLifecycleHandle, str]],
        live_documents: Sequence[Any],
    ) -> PreparedObjectBatch:
        self.assert_owner_thread()
        base = document_lifecycle.base_state or self._coordinator.state
        if base is not self._coordinator.state or not base.active:
            raise IdentitySessionError("identity_generation_failed")
        if not base.object_lifecycle_available:
            raise IdentitySessionError("object_lifecycle_unavailable")
        if any(
            lifecycle.provisional
            and (
                any(tombstone.object_ref() is object_proxy for tombstone in base.object_tombstones)
                or any(
                    candidate.object_ref() is object_proxy
                    for candidate in base.object_recreate_candidates
                )
            )
            for object_proxy, lifecycle, _internal_name in candidates
        ):
            self._coordinator.fail_capabilities(document=False, objects=True)
            raise IdentitySessionError("object_lifecycle_unavailable")
        identity_session_id = base.identity_session_id
        if identity_session_id is None:
            raise IdentitySessionError("identity_session_unavailable")
        if not any(item is document for item in live_documents):
            raise IdentitySessionError("document_not_live")
        document_entry = _matching_document_entry(
            base,
            document,
            document_lifecycle,
            tuple(live_documents),
        )

        for _attempt in range(8):
            document_id = (
                document_entry.document_id
                if document_entry is not None
                else self._generate_candidate(DocumentSessionId, "doc_")
            )
            snapshot_id = self._generate_candidate(InspectionSnapshotId, "snap_")
            prepared_objects: list[PreparedObjectIdentity] = []
            generated = {str(snapshot_id)}
            if document_entry is None:
                generated.add(str(document_id))
            collision = False
            for object_proxy, lifecycle, internal_name in candidates:
                matching = _matching_object_entry(
                    base,
                    object_proxy,
                    lifecycle,
                    internal_name,
                    document_id,
                )
                object_id = (
                    matching.object_id
                    if matching is not None
                    else self._generate_candidate(ObjectSessionId, "obj_")
                )
                is_new = matching is None
                retire_existing = matching is None and _has_current_object_entry(
                    base,
                    object_proxy,
                    lifecycle,
                    document_id,
                )
                if is_new:
                    value = str(object_id)
                    if value in generated:
                        collision = True
                    generated.add(value)
                prepared_objects.append(
                    PreparedObjectIdentity(
                        object_id=object_id,
                        object_proxy=object_proxy,
                        internal_name=internal_name,
                        lifecycle=lifecycle,
                        is_new=is_new,
                        retire_existing=retire_existing,
                    )
                )
            expected_new = (
                1
                + (1 if document_entry is None else 0)
                + sum(item.is_new for item in prepared_objects)
            )
            if collision or len(generated) != expected_new or generated & base.issued_ids:
                continue
            return PreparedObjectBatch(
                coordinator=self._coordinator,
                base_state=base,
                document_id=document_id,
                snapshot_id=snapshot_id,
                identity_session_id=identity_session_id,
                document=document,
                document_lifecycle=document_lifecycle,
                objects=tuple(prepared_objects),
                document_id_is_new=document_entry is None,
            )
        raise IdentitySessionError("identity_generation_failed")

    def clear(self) -> None:
        self.assert_owner_thread()
        self._lifecycle_tracker.clear()

    def _build_document_next_state(
        self,
        base: BridgeGenerationState,
        document: Any,
        lifecycle: DocumentLifecycleHandle,
        live_documents: tuple[Any, ...],
        document_id: DocumentSessionId,
        snapshot_id: InspectionSnapshotId,
        matching: DocumentIdentityEntry | None,
    ) -> BridgeGenerationState:
        document_records = tuple(
            record
            for record in base.document_lifecycle_records
            if record.document_ref() is not None
            and any(record.document_ref() is item for item in live_documents)
        )
        if matching is None:
            document_records = tuple(
                record for record in document_records if record.document_ref() is not document
            ) + (
                DocumentLifecycleRecord(
                    document_ref=lifecycle.document_ref,
                    epoch=lifecycle.epoch,
                    state=LifecycleState.LIVE,
                ),
            )
        entries = tuple(
            entry
            for entry in base.document_entries
            if entry.document_ref() is not None
            and any(entry.document_ref() is item for item in live_documents)
            and _document_epoch_is_live(base, entry.document_ref, entry.lifecycle_epoch)
        )
        new_ids = {str(snapshot_id)}
        if matching is None:
            entries = tuple(entry for entry in entries if entry.document_ref() is not document) + (
                _DocumentEntry(
                    document_id=document_id,
                    document_ref=lifecycle.document_ref,
                    lifecycle_epoch=lifecycle.epoch,
                    generation_marker=base.generation_marker,
                ),
            )
            new_ids.add(str(document_id))
        return replace(
            base,
            revision=base.revision + 1,
            document_lifecycle_records=document_records,
            document_entries=entries,
            issued_ids=base.issued_ids | frozenset(new_ids),
        )

    def _generate_candidate(self, model: type[_SessionId], prefix: str) -> _SessionId:
        try:
            raw = self._random_bytes(16)
            if not isinstance(raw, bytes) or len(raw) != 16:
                raise ValueError("random byte source returned an invalid candidate")
            token = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
            return model.model_validate(prefix + token)
        except Exception as exc:
            raise IdentitySessionError("identity_generation_failed") from exc


def _matching_document_entry(
    state: BridgeGenerationState,
    document: Any,
    lifecycle: DocumentLifecycleHandle,
    live_documents: tuple[Any, ...],
) -> DocumentIdentityEntry | None:
    for entry in state.document_entries:
        target = entry.document_ref()
        if (
            target is document
            and any(target is item for item in live_documents)
            and entry.generation_marker is state.generation_marker
            and entry.lifecycle_epoch is lifecycle.epoch
        ):
            return entry
    return None


def _matching_object_entry(
    state: BridgeGenerationState,
    object_proxy: Any,
    lifecycle: ObjectLifecycleHandle,
    internal_name: str,
    document_id: DocumentSessionId,
) -> ObjectIdentityEntry | None:
    for entry in state.object_entries:
        if (
            entry.object_ref() is object_proxy
            and entry.document_id == document_id
            and entry.object_lifecycle_epoch is lifecycle.epoch
            and entry.document_lifecycle_epoch is lifecycle.document_epoch
            and entry.internal_name_at_assignment == internal_name
            and entry.generation_marker is state.generation_marker
        ):
            return entry
    return None


def _has_current_object_entry(
    state: BridgeGenerationState,
    object_proxy: Any,
    lifecycle: ObjectLifecycleHandle,
    document_id: DocumentSessionId,
) -> bool:
    return any(
        entry.object_ref() is object_proxy
        and entry.document_id == document_id
        and entry.object_lifecycle_epoch is lifecycle.epoch
        and entry.document_lifecycle_epoch is lifecycle.document_epoch
        and entry.generation_marker is state.generation_marker
        for entry in state.object_entries
    )


def _document_epoch_is_live(
    state: BridgeGenerationState,
    document_ref: Callable[[], Any | None],
    epoch: object,
) -> bool:
    document = document_ref()
    return document is not None and any(
        record.state == LifecycleState.LIVE
        and record.epoch is epoch
        and record.document_ref() is document
        for record in state.document_lifecycle_records
    )
