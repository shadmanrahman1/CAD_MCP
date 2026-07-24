"""In-memory identity ownership for one active bridge generation."""

from __future__ import annotations

import base64
import secrets
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, TypeVar

from opencad_protocol.identity import (
    DocumentSessionId,
    IdentitySessionId,
    InspectionSnapshotId,
)

try:
    from .document_lifecycle import (
        DocumentLifecycleError,
        DocumentLifecycleHandle,
        DocumentLifecycleTracker,
    )
except ImportError:  # Staged FreeCAD add-on imports modules from its root directory.
    from document_lifecycle import (  # type: ignore
        DocumentLifecycleError,
        DocumentLifecycleHandle,
        DocumentLifecycleTracker,
    )

_SessionId = TypeVar(
    "_SessionId",
    DocumentSessionId,
    IdentitySessionId,
    InspectionSnapshotId,
)


class IdentitySessionError(RuntimeError):
    """Stable internal identity failure that is safe to classify by code."""

    def __init__(self, message_code: str) -> None:
        super().__init__(message_code)
        self.message_code = message_code


@dataclass(frozen=True)
class _DocumentEntry:
    document_id: DocumentSessionId
    document_ref: Callable[[], Any | None]
    lifecycle_epoch: object
    generation_marker: object


class IdentitySession:
    """GUI-thread-owned document identity map for one bridge generation."""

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
        self._lock = threading.Lock()
        self._active = True
        self._generation_marker = object()
        self._entries: list[_DocumentEntry] = []
        self._issued_ids: set[str] = set()
        self._identity_session_id = self._mint_id(IdentitySessionId, "ids_")

    @property
    def identity_session_id(self) -> IdentitySessionId:
        return self._identity_session_id

    @property
    def is_active(self) -> bool:
        with self._lock:
            return self._active

    @property
    def issued_id_count(self) -> int:
        with self._lock:
            return len(self._issued_ids)

    @property
    def document_entry_count(self) -> int:
        with self._lock:
            return len(self._entries)

    def assert_owner_thread(self) -> None:
        if threading.get_ident() != self._owner_thread_id:
            raise IdentitySessionError("identity_thread_violation")

    def probe_live_document(self, document: Any) -> DocumentLifecycleHandle:
        """Prove lifecycle-backed identity without allocating an external ID."""

        self.assert_owner_thread()
        if not self.is_active:
            raise IdentitySessionError("identity_session_unavailable")
        try:
            return self._lifecycle_tracker.probe_live(document)
        except DocumentLifecycleError as exc:
            raise IdentitySessionError(exc.message_code) from exc

    def resolve_document_snapshot(
        self,
        document: Any,
        live_documents: Sequence[Any],
    ) -> tuple[DocumentSessionId, InspectionSnapshotId]:
        """Atomically resolve document identity and mint one snapshot ID."""

        self.assert_owner_thread()
        lifecycle = self.probe_live_document(document)
        live_documents_tuple = tuple(live_documents)
        if not any(live_document is document for live_document in live_documents_tuple):
            raise IdentitySessionError("document_not_live")

        matching_entry = self._find_matching_entry(document, live_documents_tuple)
        if matching_entry is not None:
            return self._commit_existing_snapshot(
                matching_entry,
                document,
                lifecycle,
                live_documents_tuple,
            )
        return self._commit_new_document_snapshot(
            document,
            lifecycle,
            live_documents_tuple,
        )

    def _find_matching_entry(
        self,
        document: Any,
        live_documents: tuple[Any, ...],
    ) -> _DocumentEntry | None:
        with self._lock:
            if not self._active:
                raise IdentitySessionError("identity_session_unavailable")
            retained: list[_DocumentEntry] = []
            matching_entry: _DocumentEntry | None = None
            for entry in self._entries:
                target = entry.document_ref()
                if target is None:
                    continue
                if not any(target is live_document for live_document in live_documents):
                    continue
                if not self._lifecycle_tracker.is_current(target, entry.lifecycle_epoch):
                    continue
                retained.append(entry)
                if entry.generation_marker is self._generation_marker and target is document:
                    matching_entry = entry
            self._entries = retained
            return matching_entry

    def _commit_existing_snapshot(
        self,
        entry: _DocumentEntry,
        document: Any,
        lifecycle: DocumentLifecycleHandle,
        live_documents: tuple[Any, ...],
    ) -> tuple[DocumentSessionId, InspectionSnapshotId]:
        for _attempt in range(8):
            snapshot_id = self._generate_candidate(InspectionSnapshotId, "snap_")
            with self._lock:
                if not self._active:
                    raise IdentitySessionError("identity_session_unavailable")
                if not any(item is document for item in live_documents):
                    raise IdentitySessionError("document_not_live")
                if not self._lifecycle_tracker.is_current(document, lifecycle.epoch):
                    raise IdentitySessionError("identity_generation_failed")
                if entry not in self._entries or entry.lifecycle_epoch is not lifecycle.epoch:
                    raise IdentitySessionError("identity_generation_failed")
                if str(snapshot_id) in self._issued_ids:
                    continue
                self._issued_ids.add(str(snapshot_id))
                return entry.document_id, snapshot_id
        raise IdentitySessionError("identity_generation_failed")

    def _commit_new_document_snapshot(
        self,
        document: Any,
        lifecycle: DocumentLifecycleHandle,
        live_documents: tuple[Any, ...],
    ) -> tuple[DocumentSessionId, InspectionSnapshotId]:
        for _attempt in range(8):
            document_id = self._generate_candidate(DocumentSessionId, "doc_")
            snapshot_id = self._generate_candidate(InspectionSnapshotId, "snap_")
            try:
                entry = _DocumentEntry(
                    document_id=document_id,
                    document_ref=lifecycle.document_ref,
                    lifecycle_epoch=lifecycle.epoch,
                    generation_marker=self._generation_marker,
                )
            except Exception as exc:
                raise IdentitySessionError("identity_generation_failed") from exc

            with self._lock:
                if not self._active:
                    raise IdentitySessionError("identity_session_unavailable")
                if not any(item is document for item in live_documents):
                    raise IdentitySessionError("document_not_live")
                if str(document_id) in self._issued_ids or str(snapshot_id) in self._issued_ids:
                    continue
                if any(
                    candidate.generation_marker is self._generation_marker
                    and candidate.lifecycle_epoch is lifecycle.epoch
                    and candidate.document_ref() is document
                    for candidate in self._entries
                ):
                    raise IdentitySessionError("identity_generation_failed")
                if not self._lifecycle_tracker.commit_live(document, lifecycle):
                    raise IdentitySessionError("identity_generation_failed")
                self._issued_ids.update((str(document_id), str(snapshot_id)))
                self._entries.append(entry)
                return document_id, snapshot_id
        raise IdentitySessionError("identity_generation_failed")

    def clear(self) -> None:
        self.assert_owner_thread()
        with self._lock:
            self._active = False
            self._entries.clear()
            self._issued_ids.clear()
        self._lifecycle_tracker.clear()

    def _mint_id(self, model: type[_SessionId], prefix: str) -> _SessionId:
        for _attempt in range(8):
            candidate = self._generate_candidate(model, prefix)
            with self._lock:
                value = str(candidate)
                if value in self._issued_ids:
                    continue
                self._issued_ids.add(value)
                return candidate
        raise IdentitySessionError("identity_generation_failed")

    def _generate_candidate(self, model: type[_SessionId], prefix: str) -> _SessionId:
        try:
            raw = self._random_bytes(16)
            if not isinstance(raw, bytes) or len(raw) != 16:
                raise ValueError("random byte source returned an invalid candidate")
            token = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
            return model.model_validate(prefix + token)
        except Exception as exc:
            raise IdentitySessionError("identity_generation_failed") from exc
