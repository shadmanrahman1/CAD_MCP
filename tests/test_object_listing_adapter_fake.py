from __future__ import annotations

from typing import Any

from opencad_protocol.inspection import VisibilityStatus
from opencad_protocol.inspection_errors import (
    InspectionErrorCode,
    InspectionErrorDetails,
)
from opencad_protocol.object_listing import ObjectSummaryCollection
from OpenCADBridge import object_listing_adapter as adapter_module
from OpenCADBridge.document_lifecycle import DocumentLifecycleTracker
from OpenCADBridge.identity_session import IdentitySession
from OpenCADBridge.object_listing_adapter import inspect_active_document_objects
from OpenCADBridge.targeted_object_adapter import inspect_object


class _ByteSource:
    def __init__(self) -> None:
        self.value = 1

    def __call__(self, size: int) -> bytes:
        value = self.value
        self.value += 1
        return value.to_bytes(size, "big")


class _ViewObject:
    def __init__(self, visible: bool) -> None:
        self.Visibility = visible


class _Object:
    def __init__(
        self,
        document: _Document,
        name: str,
        *,
        label: str | None = None,
        type_id: str = "Part::Feature",
        visible: bool | None = True,
    ) -> None:
        self.Document = document
        self.Name = name
        self.Label = label or name
        self.TypeId = type_id
        if visible is not None:
            self.ViewObject = _ViewObject(visible)

    @property
    def Shape(self) -> Any:  # noqa: N802
        raise AssertionError("Shape must not be read")

    @property
    def State(self) -> Any:  # noqa: N802
        raise AssertionError("State must not be read")

    @property
    def PropertiesList(self) -> Any:  # noqa: N802
        raise AssertionError("PropertiesList must not be read")

    @property
    def InList(self) -> Any:  # noqa: N802
        raise AssertionError("InList must not be read")

    @property
    def OutList(self) -> Any:  # noqa: N802
        raise AssertionError("OutList must not be read")


class _SequencedNameObject:
    def __init__(self, document: _Document, names: list[str]) -> None:
        self.Document = document
        self._names = names
        self._index = 0
        self.Label = "Sequenced"
        self.TypeId = "Part::Feature"
        self.ViewObject = _ViewObject(True)

    @property
    def Name(self) -> str:  # noqa: N802
        index = min(self._index, len(self._names) - 1)
        self._index += 1
        return self._names[index]


class _IndexedCollection:
    def __init__(self, values: list[_Object]) -> None:
        self.values = values
        self.indexes: list[int] = []

    def __len__(self) -> int:
        return len(self.values)

    def __getitem__(self, index: int) -> _Object:
        self.indexes.append(index)
        return self.values[index]

    def __iter__(self) -> Any:
        raise AssertionError("collection must not be iterated")


class _Document:
    def __init__(self) -> None:
        self.Name = "Unnamed"
        self.Label = "Fixture"
        self._modified = False
        self._collections: list[_IndexedCollection] = []
        self._current_collection: _IndexedCollection | None = None
        self.objects_accesses = 0

    @property
    def Objects(self) -> _IndexedCollection:  # noqa: N802
        self.objects_accesses += 1
        index = min(self.objects_accesses - 1, len(self._collections) - 1)
        self._current_collection = self._collections[index]
        return self._current_collection

    def getObject(self, name: str) -> _Object | None:  # noqa: N802
        if self._current_collection is None:
            return None
        return next(
            (item for item in self._current_collection.values if item.Name == name),
            None,
        )

    def isModified(self) -> bool:  # noqa: N802
        return self._modified

    def set_sequences(self, *values: list[_Object]) -> None:
        self._collections = [_IndexedCollection(items) for items in values]


class _FreeCAD:
    def __init__(self, document: _Document | None) -> None:
        self.document = document

    def activeDocument(self) -> _Document | None:  # noqa: N802
        return self.document

    def listDocuments(self) -> dict[str, _Document]:  # noqa: N802
        return {"Unnamed": self.document} if self.document is not None else {}


def _runtime() -> tuple[DocumentLifecycleTracker, IdentitySession]:
    tracker = DocumentLifecycleTracker()
    tracker.activate(object_backed=True)
    return tracker, IdentitySession(
        lifecycle_tracker=tracker,
        random_bytes=_ByteSource(),
    )


def _inspect(
    freecad: _FreeCAD,
    tracker: DocumentLifecycleTracker,
    session: IdentitySession,
    request_id: str = "objects-1",
) -> dict[str, Any]:
    return inspect_active_document_objects(
        freecad_module=freecad,
        identity_session=session,
        lifecycle_tracker=tracker,
        request_id=request_id,
    )


def test_no_active_document_is_frozen_domain_error_without_new_ids() -> None:
    tracker, session = _runtime()
    before = session.issued_id_count

    outcome = _inspect(_FreeCAD(None), tracker, session)

    error = InspectionErrorDetails.model_validate(outcome)
    assert error.code == InspectionErrorCode.NO_ACTIVE_DOCUMENT
    assert session.issued_id_count == before


def test_one_object_maps_only_allowlisted_fields_and_uses_two_acquisitions() -> None:
    tracker, session = _runtime()
    document = _Document()
    item = _Object(document, "Box", label="Fixture box", type_id="Part::Box")
    document.set_sequences([item], [item])

    collection = ObjectSummaryCollection.model_validate(
        _inspect(_FreeCAD(document), tracker, session)
    )

    assert document.objects_accesses == 2
    assert collection.total_object_count == 1
    assert collection.objects[0].internal_name == "Box"
    assert collection.objects[0].visibility == VisibilityStatus.VISIBLE
    assert collection.objects[0].has_shape is None
    assert collection.objects[0].property_categories == ()


def test_delete_terminal_change_list_and_fresh_recreate_rotate_identity() -> None:
    tracker, session = _runtime()
    document = _Document()
    deleted = _Object(document, "Cylinder", type_id="Part::Cylinder")
    survivor = _Object(document, "Box", type_id="Part::Box")
    document.set_sequences([deleted, survivor], [deleted, survivor])
    freecad = _FreeCAD(document)

    before = ObjectSummaryCollection.model_validate(_inspect(freecad, tracker, session))
    before_by_name = {item.internal_name: item for item in before.objects}
    old_id = before_by_name["Cylinder"].object_id
    survivor_id = before_by_name["Box"].object_id

    assert tracker.mark_object_deleted(deleted)
    document.set_sequences([survivor], [survivor])
    deleted.Document = None  # type: ignore[assignment]
    tracker.mark_object_changed(deleted, "Label", current_membership_proven=None)

    stale = InspectionErrorDetails.model_validate(
        inspect_object(
            freecad_module=freecad,
            identity_session=session,
            lifecycle_tracker=tracker,
            object_id=old_id,
            request_id="old-after-delete",
        )
    )
    assert stale.code == InspectionErrorCode.STALE_OBJECT_ID
    after_delete = ObjectSummaryCollection.model_validate(
        _inspect(freecad, tracker, session, "objects-after-delete")
    )
    assert [item.internal_name for item in after_delete.objects] == ["Box"]
    assert after_delete.objects[0].object_id == survivor_id

    recreated = _Object(document, "Cylinder", type_id="Part::Cylinder")
    document.set_sequences([survivor, recreated], [survivor, recreated])
    tracker.mark_object_changed(recreated, "Label", current_membership_proven=True)
    assert tracker.register_created_object(
        recreated,
        document,
        current_membership_proven=True,
    )
    after_recreate = ObjectSummaryCollection.model_validate(
        _inspect(freecad, tracker, session, "objects-after-recreate")
    )
    after_by_name = {item.internal_name: item for item in after_recreate.objects}
    assert after_by_name["Box"].object_id == survivor_id
    assert after_by_name["Cylinder"].object_id != old_id
    stale_again = InspectionErrorDetails.model_validate(
        inspect_object(
            freecad_module=freecad,
            identity_session=session,
            lifecycle_tracker=tracker,
            object_id=old_id,
            request_id="old-after-recreate",
        )
    )
    assert stale_again.code == InspectionErrorCode.STALE_OBJECT_ID


def test_missing_view_object_is_unknown_and_native_order_is_preserved() -> None:
    tracker, session = _runtime()
    document = _Document()
    first = _Object(document, "First", visible=None)
    second = _Object(document, "Second", visible=False)
    document.set_sequences([first, second], [first, second])

    collection = ObjectSummaryCollection.model_validate(
        _inspect(_FreeCAD(document), tracker, session)
    )

    assert [item.internal_name for item in collection.objects] == ["First", "Second"]
    assert collection.objects[0].visibility == VisibilityStatus.UNKNOWN
    assert collection.objects[1].visibility == VisibilityStatus.HIDDEN


def test_first_attempt_collection_instability_retries_once_without_issuing_ids() -> None:
    tracker, session = _runtime()
    document = _Document()
    first = _Object(document, "First")
    replacement = _Object(document, "Replacement")
    document.set_sequences(
        [first],
        [replacement],
        [replacement],
        [replacement],
    )
    before = session.issued_id_count

    collection = ObjectSummaryCollection.model_validate(
        _inspect(_FreeCAD(document), tracker, session)
    )

    assert document.objects_accesses == 4
    assert collection.objects[0].internal_name == "Replacement"
    assert session.issued_id_count == before + 3


def test_long_valid_labels_trigger_maximal_byte_truncation() -> None:
    tracker, session = _runtime()
    document = _Document()
    objects = [
        _Object(
            document,
            f"Object{index}",
            label=("L" * 250) + f"{index:03d}",
            type_id="Part::Feature",
        )
        for index in range(300)
    ]
    document.set_sequences(objects, objects)

    collection = ObjectSummaryCollection.model_validate(
        _inspect(_FreeCAD(document), tracker, session, request_id="R" * 128)
    )

    assert 0 < len(collection.objects) < 300
    assert collection.truncation.truncated
    assert collection.truncation.omitted_node_count == 300 - len(collection.objects)
    assert session.object_entry_count == len(collection.objects)


def test_required_field_failure_is_sanitized_and_commits_no_object_ids() -> None:
    tracker, session = _runtime()
    document = _Document()
    item = _Object(document, "Box")
    item.TypeId = "not valid type id!"
    document.set_sequences([item], [item], [item], [item])
    before = session.issued_id_count

    outcome = _inspect(_FreeCAD(document), tracker, session)

    error = InspectionErrorDetails.model_validate(outcome)
    assert error.code == InspectionErrorCode.FREECAD_INSPECTION_FAILED
    assert error.message_code == "object_field_read_failed"
    assert session.issued_id_count == before


def test_post_preparation_name_change_discards_first_batch_and_retries() -> None:
    tracker, session = _runtime()
    document = _Document()
    item = _SequencedNameObject(
        document,
        ["Initial", "Initial", "Changed", "Changed", "Changed", "Changed"],
    )
    document.set_sequences([item], [item], [item], [item])  # type: ignore[list-item]
    before = session.issued_id_count

    collection = ObjectSummaryCollection.model_validate(
        _inspect(_FreeCAD(document), tracker, session)
    )

    assert document.objects_accesses == 4
    assert collection.objects[0].internal_name == "Changed"
    assert session.issued_id_count == before + 3


def test_post_preparation_membership_change_discards_first_batch_and_retries(
    monkeypatch: Any,
) -> None:
    tracker, session = _runtime()
    document = _Document()
    first = _Object(document, "First")
    replacement = _Object(document, "Replacement")
    document.set_sequences(
        [first],
        [first],
        [replacement],
        [replacement],
    )
    before = session.issued_id_count
    original_prepare = adapter_module._prepare_largest_response
    preparation_count = 0

    def remove_first_membership(**kwargs: Any) -> Any:
        nonlocal preparation_count
        prepared = original_prepare(**kwargs)
        preparation_count += 1
        if preparation_count == 1:
            assert document._current_collection is not None
            document._current_collection.values.clear()
        return prepared

    monkeypatch.setattr(
        adapter_module,
        "_prepare_largest_response",
        remove_first_membership,
    )

    collection = ObjectSummaryCollection.model_validate(
        _inspect(_FreeCAD(document), tracker, session)
    )

    assert document.objects_accesses == 4
    assert collection.objects[0].internal_name == "Replacement"
    assert session.issued_id_count == before + 3


def test_501_objects_inspects_only_first_500_per_phase() -> None:
    tracker, session = _runtime()
    document = _Document()
    objects = [_Object(document, f"Object{index}") for index in range(501)]
    document.set_sequences(objects, objects)

    collection = ObjectSummaryCollection.model_validate(
        _inspect(_FreeCAD(document), tracker, session)
    )

    assert collection.total_object_count == 501
    assert collection.truncation.truncated
    assert all(len(source.indexes) == 500 for source in document._collections)
    assert all(max(source.indexes) == 499 for source in document._collections)


def test_document_count_limit_and_first_object_wire_limit_fail_without_ids(
    monkeypatch: Any,
) -> None:
    tracker, session = _runtime()
    document = _Document()
    first = _Object(document, "First")
    second = _Object(document, "Second")
    document.set_sequences([first, second], [first, second])
    before = session.issued_id_count
    monkeypatch.setattr(adapter_module, "MAX_DOCUMENT_OBJECT_COUNT", 1)

    count_error = InspectionErrorDetails.model_validate(
        _inspect(_FreeCAD(document), tracker, session)
    )

    assert count_error.code == InspectionErrorCode.INSPECTION_LIMIT_EXCEEDED
    assert count_error.message_code == "document_object_count_limit_exceeded"
    assert session.issued_id_count == before

    monkeypatch.setattr(adapter_module, "MAX_DOCUMENT_OBJECT_COUNT", 1_000_000)
    monkeypatch.setattr(adapter_module, "MAX_PAYLOAD_BYTES", 64)
    document.objects_accesses = 0
    document.set_sequences([first], [first])
    wire_error = InspectionErrorDetails.model_validate(
        _inspect(_FreeCAD(document), tracker, session)
    )
    assert wire_error.code == InspectionErrorCode.INSPECTION_LIMIT_EXCEEDED
    assert wire_error.message_code == "response_size_limit_exceeded"
    assert session.issued_id_count == before


def test_repeated_100_calls_keep_object_id_and_mint_unique_snapshots() -> None:
    tracker, session = _runtime()
    document = _Document()
    item = _Object(document, "Box")
    document.set_sequences([item])
    object_ids = set()
    snapshot_ids = set()

    for index in range(100):
        collection = ObjectSummaryCollection.model_validate(
            _inspect(_FreeCAD(document), tracker, session, request_id=f"repeat-{index}")
        )
        object_ids.add(collection.objects[0].object_id)
        snapshot_ids.add(collection.snapshot_id)

    assert len(object_ids) == 1
    assert len(snapshot_ids) == 100
