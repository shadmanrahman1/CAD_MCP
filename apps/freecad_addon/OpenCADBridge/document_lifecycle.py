"""Generation-owned FreeCAD document lifecycle tracking."""

from __future__ import annotations

import threading
import weakref
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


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


@dataclass
class _LifecycleRecord:
    document_ref: Callable[[], Any | None]
    epoch: object
    is_live: bool


class _StrongDocumentReference:
    """Observer-owned fallback for proxies that reject weak references."""

    def __init__(self, document: Any) -> None:
        self._document = document

    def __call__(self) -> Any | None:
        return self._document

    def clear(self) -> None:
        self._document = None


class DocumentLifecycleTracker:
    """Track close/reopen boundaries without exposing proxy-derived identity."""

    def __init__(self, *, owner_thread_id: int | None = None) -> None:
        self._owner_thread_id = owner_thread_id or threading.get_ident()
        self._lock = threading.Lock()
        self._active = True
        self._available = False
        self._observer_backed = False
        self._records: list[_LifecycleRecord] = []

    @property
    def is_available(self) -> bool:
        with self._lock:
            return self._active and self._available

    @property
    def record_count(self) -> int:
        with self._lock:
            return len(self._records)

    def assert_owner_thread(self) -> None:
        if threading.get_ident() != self._owner_thread_id:
            raise DocumentLifecycleError("identity_thread_violation")

    def activate(self, *, observer_backed: bool = False) -> None:
        self.assert_owner_thread()
        with self._lock:
            if not self._active:
                raise DocumentLifecycleError("identity_lifecycle_unavailable")
            self._available = True
            self._observer_backed = observer_backed

    def probe_live(self, document: Any) -> DocumentLifecycleHandle:
        """Return a current or provisional epoch without mutating lifecycle state."""

        self.assert_owner_thread()
        try:
            document_ref = weakref.ref(document)
        except TypeError:
            with self._lock:
                observer_backed = self._active and self._available and self._observer_backed
            if not observer_backed:
                raise DocumentLifecycleError("identity_generation_failed") from None
            document_ref = _StrongDocumentReference(document)
        except Exception as exc:
            raise DocumentLifecycleError("identity_generation_failed") from exc
        if document_ref() is not document:
            raise DocumentLifecycleError("identity_generation_failed")

        with self._lock:
            if not self._active or not self._available:
                raise DocumentLifecycleError("identity_lifecycle_unavailable")
            retained: list[_LifecycleRecord] = []
            matching: _LifecycleRecord | None = None
            for record in self._records:
                target = record.document_ref()
                if target is None:
                    continue
                retained.append(record)
                if target is document:
                    matching = record
            self._records = retained

            if matching is not None and matching.is_live:
                return DocumentLifecycleHandle(matching.document_ref, matching.epoch)
            return DocumentLifecycleHandle(document_ref, object())

    def commit_live(self, document: Any, handle: DocumentLifecycleHandle) -> bool:
        """Commit one provisional epoch after identity candidates are valid."""

        self.assert_owner_thread()
        if handle.document_ref() is not document:
            return False
        with self._lock:
            if not self._active or not self._available:
                return False
            matching: _LifecycleRecord | None = None
            for record in self._records:
                if record.document_ref() is document:
                    matching = record
                    break
            if matching is not None and matching.is_live:
                return matching.epoch is handle.epoch
            if matching is not None and matching.epoch is handle.epoch:
                return False
            if matching is not None:
                self._records.remove(matching)
            self._records.append(
                _LifecycleRecord(
                    document_ref=handle.document_ref,
                    epoch=handle.epoch,
                    is_live=True,
                )
            )
            return True

    def register_live(self, document: Any) -> DocumentLifecycleHandle:
        """Register a lifecycle directly for observer and identity unit tests."""

        handle = self.probe_live(document)
        if not self.commit_live(document, handle):
            raise DocumentLifecycleError("identity_generation_failed")
        return handle

    def mark_document_closed(self, document: Any) -> bool:
        with self._lock:
            if not self._active:
                return False
        self.assert_owner_thread()
        with self._lock:
            for record in self._records:
                if record.document_ref() is document:
                    if not record.is_live:
                        return False
                    record.is_live = False
                    clear_reference = getattr(record.document_ref, "clear", None)
                    if callable(clear_reference):
                        clear_reference()
                    return True
        return False

    def is_current(self, document: Any, epoch: object) -> bool:
        self.assert_owner_thread()
        with self._lock:
            if not self._active or not self._available:
                return False
            return any(
                record.is_live and record.epoch is epoch and record.document_ref() is document
                for record in self._records
            )

    def fail_closed(self) -> None:
        """Make lifecycle-dependent identity unavailable without proxy access."""

        with self._lock:
            self._available = False
            self._observer_backed = False
            for record in self._records:
                clear_reference = getattr(record.document_ref, "clear", None)
                if callable(clear_reference):
                    clear_reference()
            self._records.clear()

    def clear(self) -> None:
        self.assert_owner_thread()
        with self._lock:
            self._active = False
            self._available = False
            self._observer_backed = False
            for record in self._records:
                clear_reference = getattr(record.document_ref, "clear", None)
                if callable(clear_reference):
                    clear_reference()
            self._records.clear()


class FreeCADDocumentObserverBinding:
    """Attach one tracker to FreeCAD's documented document-observer surface."""

    def __init__(self, freecad_module: Any, tracker: DocumentLifecycleTracker) -> None:
        self._freecad_module = freecad_module
        self._tracker = tracker
        self._observer = _FreeCADDocumentObserver(tracker)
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
            self._tracker.activate(observer_backed=True)
        except Exception:
            if observer_added:
                try:
                    remove_observer(self._observer)
                except Exception:
                    pass
            self._tracker.fail_closed()
            return False
        self._attached = True
        return True

    def detach(self) -> None:
        self._tracker.assert_owner_thread()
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


class _FreeCADDocumentObserver:
    def __init__(self, tracker: DocumentLifecycleTracker) -> None:
        self._tracker = tracker

    def slotDeletedDocument(self, document: Any) -> None:  # noqa: N802 - FreeCAD API name.
        try:
            self._tracker.mark_document_closed(document)
        except Exception:
            self._tracker.fail_closed()
