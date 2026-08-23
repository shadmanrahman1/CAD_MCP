from __future__ import annotations

from typing import Any

from opencad_protocol.inspection_errors import InspectionErrorCode, InspectionErrorDetails
from opencad_protocol.object_inspection import QuantityPropertyValue, TargetedObjectInspection
from opencad_protocol.validation import ProtocolValidationError
from OpenCADBridge import targeted_object_adapter as adapter_module
from OpenCADBridge.document_lifecycle import DocumentLifecycleTracker
from OpenCADBridge.identity_session import IdentitySession
from OpenCADBridge.targeted_object_adapter import inspect_object


class _ByteSource:
    def __init__(self) -> None:
        self.value = 1

    def __call__(self, size: int) -> bytes:
        value = self.value
        self.value += 1
        return value.to_bytes(size, "big")


class _Quantity:
    def __init__(self, value: int | float) -> None:
        self.Value = value

    def getValueAs(self, _unit: str) -> _Quantity:  # noqa: N802
        return self


class _Document:
    def __init__(self) -> None:
        self.Name = "Fixture"
        self.Objects: list[_Object] = []

    def getObject(self, name: str) -> _Object | None:  # noqa: N802
        return next((item for item in self.Objects if item.Name == name), None)

    def recompute(self) -> None:
        raise AssertionError("targeted inspection must not recompute")


class _Object:
    def __init__(
        self,
        document: _Document,
        *,
        name: str = "Box",
        type_id: str = "Part::Box",
        label: str = "Fixture box",
    ) -> None:
        self.Document = document
        self.Name = name
        self.Label = label
        self.TypeId = type_id
        self._types = {
            "Length": "App::PropertyLength",
            "Width": "App::PropertyLength",
            "Height": "App::PropertyLength",
        }
        self._values: dict[str, Any] = {
            "Length": _Quantity(10),
            "Width": _Quantity(20),
            "Height": _Quantity(30),
        }
        document.Objects.append(self)

    def getTypeIdOfProperty(self, name: str) -> str:  # noqa: N802
        return self._types.get(name, "")

    def getPropertyByName(self, name: str) -> Any:  # noqa: N802
        return self._values.get(name)

    @property
    def Shape(self) -> Any:  # noqa: N802
        raise AssertionError("Shape must not be read")

    @property
    def Geometry(self) -> Any:  # noqa: N802
        raise AssertionError("Geometry must not be read")

    @property
    def Placement(self) -> Any:  # noqa: N802
        raise AssertionError("Placement must not be read")

    @property
    def ExpressionEngine(self) -> Any:  # noqa: N802
        raise AssertionError("expressions must not be read")

    @property
    def OutList(self) -> Any:  # noqa: N802
        raise AssertionError("relationship graphs must not be read")


class _UnstableObject(_Object):
    def __init__(self, document: _Document) -> None:
        self._label_reads = 0
        super().__init__(document)

    @property
    def Label(self) -> str:  # noqa: N802
        self._label_reads += 1
        return f"Label {self._label_reads}"

    @Label.setter
    def Label(self, _value: str) -> None:  # noqa: N802
        pass


class _OnceUnstableObject(_Object):
    def __init__(self, document: _Document) -> None:
        self._labels = iter(("First", "Second", "Stable", "Stable", "Stable"))
        super().__init__(document)

    @property
    def Label(self) -> str:  # noqa: N802
        return next(self._labels, "Stable")

    @Label.setter
    def Label(self, _value: str) -> None:  # noqa: N802
        pass


class _FreeCAD:
    def __init__(self, document: _Document | None) -> None:
        self.document = document

    def activeDocument(self) -> _Document | None:  # noqa: N802
        return self.document

    def listDocuments(self) -> dict[str, _Document]:  # noqa: N802
        return {"Fixture": self.document} if self.document is not None else {}


def _listed_identity(
    document: _Document,
    item: _Object,
) -> tuple[DocumentLifecycleTracker, IdentitySession, Any]:
    tracker = DocumentLifecycleTracker()
    tracker.activate(object_backed=True)
    session = IdentitySession(lifecycle_tracker=tracker, random_bytes=_ByteSource())
    document_handle = session.probe_live_document(document)
    object_handle = tracker.probe_object(document, document_handle, item)
    batch = session.prepare_object_snapshot(
        document,
        document_handle,
        ((item, object_handle, item.Name),),
        (document,),
    )
    change = batch.select_prefix(1)
    assert change.coordinator.replace_if_current(change.base_state, change.next_state)
    change.release_after_commit()
    return tracker, session, batch.objects[0].object_id


def test_box_inspection_is_typed_sorted_complete_and_non_mutating() -> None:
    document = _Document()
    item = _Object(document)
    tracker, session, object_id = _listed_identity(document, item)
    before = (item.Name, item.Label, tuple(item._values), session.object_entry_count)

    payload = inspect_object(
        freecad_module=_FreeCAD(document),
        identity_session=session,
        lifecycle_tracker=tracker,
        object_id=object_id,
        request_id="inspect-box",
    )

    result = TargetedObjectInspection.model_validate(payload)
    assert result.object_id == object_id
    assert [entry.property_id for entry in result.properties] == ["height", "length", "width"]
    quantities = tuple(entry.value for entry in result.properties)
    assert all(isinstance(value, QuantityPropertyValue) for value in quantities)
    assert [value.display for value in quantities if isinstance(value, QuantityPropertyValue)] == [
        "30 mm",
        "10 mm",
        "20 mm",
    ]
    assert result.complete is True
    assert result.truncated is False
    assert (item.Name, item.Label, tuple(item._values), session.object_entry_count) == before


def test_metadata_only_type_succeeds_without_property_api_access() -> None:
    document = _Document()
    item = _Object(document, name="Body", type_id="PartDesign::Body", label="Body")
    tracker, session, object_id = _listed_identity(document, item)

    result = TargetedObjectInspection.model_validate(
        inspect_object(
            freecad_module=_FreeCAD(document),
            identity_session=session,
            lifecycle_tracker=tracker,
            object_id=object_id,
            request_id="inspect-body",
        )
    )

    assert result.capability.classification == "metadata_only"
    assert result.properties == ()


def test_unsupported_required_property_and_stale_id_fail_closed_without_snapshot() -> None:
    document = _Document()
    item = _Object(document, type_id="App::Feature")
    tracker, session, object_id = _listed_identity(document, item)
    before = session.issued_id_count

    unsupported = InspectionErrorDetails.model_validate(
        inspect_object(
            freecad_module=_FreeCAD(document),
            identity_session=session,
            lifecycle_tracker=tracker,
            object_id=object_id,
            request_id="unsupported",
        )
    )
    assert unsupported.message_code == "unsupported_object_type"
    assert session.issued_id_count == before

    item.TypeId = "Part::Box"
    item._types.pop("Width")
    missing = InspectionErrorDetails.model_validate(
        inspect_object(
            freecad_module=_FreeCAD(document),
            identity_session=session,
            lifecycle_tracker=tracker,
            object_id=object_id,
            request_id="missing",
        )
    )
    assert missing.message_code == "required_property_unavailable"
    assert session.issued_id_count == before

    document.Objects.remove(item)
    stale = InspectionErrorDetails.model_validate(
        inspect_object(
            freecad_module=_FreeCAD(document),
            identity_session=session,
            lifecycle_tracker=tracker,
            object_id=object_id,
            request_id="stale",
        )
    )
    assert stale.code == InspectionErrorCode.STALE_OBJECT_ID
    assert session.issued_id_count == before


def test_two_unstable_attempts_return_sanitized_failure_without_commit() -> None:
    document = _Document()
    item = _UnstableObject(document)
    tracker, session, object_id = _listed_identity(document, item)
    before = session.issued_id_count

    error = InspectionErrorDetails.model_validate(
        inspect_object(
            freecad_module=_FreeCAD(document),
            identity_session=session,
            lifecycle_tracker=tracker,
            object_id=object_id,
            request_id="unstable",
        )
    )

    assert error.message_code == "object_property_snapshot_unstable"
    assert session.issued_id_count == before


def test_first_unstable_attempt_then_stable_attempt_succeeds_once() -> None:
    document = _Document()
    item = _OnceUnstableObject(document)
    tracker, session, object_id = _listed_identity(document, item)
    before = session.issued_id_count

    result = TargetedObjectInspection.model_validate(
        inspect_object(
            freecad_module=_FreeCAD(document),
            identity_session=session,
            lifecycle_tracker=tracker,
            object_id=object_id,
            request_id="retry-stable",
        )
    )

    assert result.label == "Stable"
    assert session.issued_id_count == before + 1


def test_size_and_schema_failure_commit_no_snapshot(monkeypatch: Any) -> None:
    document = _Document()
    item = _Object(document)
    tracker, session, object_id = _listed_identity(document, item)
    before = session.issued_id_count

    monkeypatch.setattr(adapter_module, "MAX_PAYLOAD_BYTES", 1)
    oversized = InspectionErrorDetails.model_validate(
        inspect_object(
            freecad_module=_FreeCAD(document),
            identity_session=session,
            lifecycle_tracker=tracker,
            object_id=object_id,
            request_id="oversized",
        )
    )
    assert oversized.code == InspectionErrorCode.INSPECTION_LIMIT_EXCEEDED
    assert session.issued_id_count == before

    monkeypatch.setattr(adapter_module, "MAX_PAYLOAD_BYTES", 65_536)

    def invalid_schema(**_kwargs: Any) -> None:
        raise ProtocolValidationError("fixture-only schema failure")

    monkeypatch.setattr(adapter_module, "TargetedObjectInspection", invalid_schema)
    invalid = InspectionErrorDetails.model_validate(
        inspect_object(
            freecad_module=_FreeCAD(document),
            identity_session=session,
            lifecycle_tracker=tracker,
            object_id=object_id,
            request_id="invalid-schema",
        )
    )
    assert invalid.message_code == "schema_validation_failed"
    assert session.issued_id_count == before


def test_no_active_document_is_domain_error() -> None:
    document = _Document()
    item = _Object(document)
    tracker, session, object_id = _listed_identity(document, item)

    error = InspectionErrorDetails.model_validate(
        inspect_object(
            freecad_module=_FreeCAD(None),
            identity_session=session,
            lifecycle_tracker=tracker,
            object_id=object_id,
            request_id="none",
        )
    )
    assert error.code == InspectionErrorCode.NO_ACTIVE_DOCUMENT
