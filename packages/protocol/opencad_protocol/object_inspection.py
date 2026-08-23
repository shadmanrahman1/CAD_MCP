"""Strict targeted-object request and typed scalar result contracts."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from typing import Any, Literal, TypeAlias

from opencad_protocol.identity import (
    DocumentSessionId,
    IdentitySessionId,
    InspectionSnapshotId,
    ObjectSessionId,
)
from opencad_protocol.inspection import clean_bounded_text, clean_type_id
from opencad_protocol.limits import (
    MAX_INTERNAL_NAME_LENGTH,
    MAX_LABEL_LENGTH,
    TARGETED_OBJECT_INSPECTION_SCHEMA_VERSION,
)
from opencad_protocol.validation import (
    ProtocolValidationError,
    ensure_mapping,
    reject_unknown_fields,
    require_bool,
    require_nonnegative_int,
    require_string,
)

OBJECT_INSPECT_METHOD = "object.inspect"
TARGETED_INSPECTION_ORDERING = "property_id_ascending"
TARGETED_INSPECTION_SCOPE = "curated_type_registry"
MAX_TARGETED_PROPERTIES = 16
MAX_QUANTITY_DISPLAY_BYTES = 32
MAX_LENGTH_MM = 1_000_000_000.0
MAX_ANGLE_DEG = 360.0

_PROPERTY_ID = re.compile(r"^[a-z][a-z0-9_]{0,31}$")


@dataclass(frozen=True)
class ObjectInspectRequest:
    object_id: ObjectSessionId

    def __post_init__(self) -> None:
        object.__setattr__(self, "object_id", ObjectSessionId.model_validate(self.object_id))

    @classmethod
    def model_validate(cls, payload: Any) -> ObjectInspectRequest:
        mapping = ensure_mapping(payload, "ObjectInspectRequest")
        reject_unknown_fields(mapping, {"object_id"}, "ObjectInspectRequest")
        return cls(object_id=ObjectSessionId.model_validate(mapping.get("object_id")))

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {"object_id": str(self.object_id)}


@dataclass(frozen=True)
class BooleanPropertyValue:
    value: bool
    kind: Literal["boolean"] = "boolean"

    def __post_init__(self) -> None:
        if self.kind != "boolean" or type(self.value) is not bool:
            raise ProtocolValidationError("boolean property value is invalid")

    @classmethod
    def model_validate(cls, payload: Any) -> BooleanPropertyValue:
        if isinstance(payload, cls):
            return payload
        mapping = ensure_mapping(payload, "BooleanPropertyValue")
        reject_unknown_fields(mapping, {"kind", "value"}, "BooleanPropertyValue")
        if require_string(mapping, "kind") != "boolean":
            raise ProtocolValidationError("boolean property kind is invalid")
        return cls(value=require_bool(mapping, "value"))

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {"kind": self.kind, "value": self.value}


@dataclass(frozen=True)
class QuantityPropertyValue:
    number: float
    unit: Literal["mm", "deg"]
    display: str
    kind: Literal["quantity"] = "quantity"

    def __post_init__(self) -> None:
        if self.kind != "quantity":
            raise ProtocolValidationError("quantity property kind is invalid")
        if type(self.number) is not float or not math.isfinite(self.number):
            raise ProtocolValidationError("quantity number must be a finite float")
        if self.number == 0.0 and math.copysign(1.0, self.number) < 0:
            raise ProtocolValidationError("quantity number must not be negative zero")
        if self.unit not in {"mm", "deg"}:
            raise ProtocolValidationError("quantity unit is invalid")
        maximum = MAX_LENGTH_MM if self.unit == "mm" else MAX_ANGLE_DEG
        if not 0.0 <= self.number <= maximum:
            raise ProtocolValidationError("quantity number is out of bounds")
        expected = canonical_quantity_display(self.number, self.unit)
        if self.display != expected:
            raise ProtocolValidationError("quantity display is not canonical")

    @classmethod
    def model_validate(cls, payload: Any) -> QuantityPropertyValue:
        if isinstance(payload, cls):
            return payload
        mapping = ensure_mapping(payload, "QuantityPropertyValue")
        reject_unknown_fields(
            mapping,
            {"kind", "number", "unit", "display"},
            "QuantityPropertyValue",
        )
        if require_string(mapping, "kind") != "quantity":
            raise ProtocolValidationError("quantity property kind is invalid")
        number = mapping.get("number")
        if type(number) is not float:
            raise ProtocolValidationError("quantity number must be a float")
        return cls(
            number=number,
            unit=require_string(mapping, "unit"),  # type: ignore[arg-type]
            display=require_string(
                mapping,
                "display",
                max_length=MAX_QUANTITY_DISPLAY_BYTES,
            ),
        )

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "number": self.number,
            "unit": self.unit,
            "display": self.display,
        }


def canonical_quantity_display(number: float, unit: str) -> str:
    token = format(number, ".15g")
    if token == "-0":
        token = "0"
    display = f"{token} {unit}"
    try:
        encoded = display.encode("ascii")
    except UnicodeEncodeError as exc:
        raise ProtocolValidationError("quantity display must be ASCII") from exc
    if len(encoded) > MAX_QUANTITY_DISPLAY_BYTES:
        raise ProtocolValidationError("quantity display is too long")
    return display


PropertyValue: TypeAlias = BooleanPropertyValue | QuantityPropertyValue


def parse_property_value(payload: Any) -> PropertyValue:
    mapping = ensure_mapping(payload, "PropertyValue")
    kind = require_string(mapping, "kind")
    if kind == "boolean":
        return BooleanPropertyValue.model_validate(mapping)
    if kind == "quantity":
        return QuantityPropertyValue.model_validate(mapping)
    raise ProtocolValidationError("unknown property value kind")


@dataclass(frozen=True)
class ObjectInspectionCapability:
    classification: Literal["curated_properties", "metadata_only"]
    supported_groups: tuple[Literal["dimensions", "state"], ...]
    property_count: int
    cost: Literal["low"] = "low"
    write_enabled: Literal[False] = False

    def __post_init__(self) -> None:
        if self.classification not in {"curated_properties", "metadata_only"}:
            raise ProtocolValidationError("inspection classification is invalid")
        groups = tuple(self.supported_groups)
        if groups != tuple(sorted(set(groups))) or any(
            group not in {"dimensions", "state"} for group in groups
        ):
            raise ProtocolValidationError("supported_groups must be sorted and unique")
        object.__setattr__(self, "supported_groups", groups)
        if (
            not isinstance(self.property_count, int)
            or isinstance(self.property_count, bool)
            or not 0 <= self.property_count <= MAX_TARGETED_PROPERTIES
        ):
            raise ProtocolValidationError("property_count is out of bounds")
        if self.cost != "low" or self.write_enabled is not False:
            raise ProtocolValidationError("inspection capability flags are invalid")
        if self.classification == "metadata_only" and (groups or self.property_count != 0):
            raise ProtocolValidationError("metadata-only capability cannot expose properties")
        if self.classification == "curated_properties" and self.property_count == 0:
            raise ProtocolValidationError("curated capability requires properties")

    @classmethod
    def model_validate(cls, payload: Any) -> ObjectInspectionCapability:
        if isinstance(payload, cls):
            return payload
        mapping = ensure_mapping(payload, "ObjectInspectionCapability")
        reject_unknown_fields(
            mapping,
            {"classification", "cost", "supported_groups", "property_count", "write_enabled"},
            "ObjectInspectionCapability",
        )
        raw_groups = mapping.get("supported_groups")
        if not isinstance(raw_groups, list | tuple):
            raise ProtocolValidationError("supported_groups must be a list")
        groups = tuple(require_string({"group": item}, "group") for item in raw_groups)
        return cls(
            classification=require_string(mapping, "classification"),  # type: ignore[arg-type]
            cost=require_string(mapping, "cost"),  # type: ignore[arg-type]
            supported_groups=groups,  # type: ignore[arg-type]
            property_count=require_nonnegative_int(mapping, "property_count"),
            write_enabled=require_bool(mapping, "write_enabled"),  # type: ignore[arg-type]
        )

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {
            "classification": self.classification,
            "cost": self.cost,
            "supported_groups": list(self.supported_groups),
            "property_count": self.property_count,
            "write_enabled": self.write_enabled,
        }


@dataclass(frozen=True)
class TypedPropertyEntry:
    property_id: str
    label: str
    group: Literal["dimensions", "state"]
    value: PropertyValue
    source: Literal["freecad_property"] = "freecad_property"
    confidence: Literal["reported"] = "reported"
    editable: Literal[False] = False

    def __post_init__(self) -> None:
        if not isinstance(self.property_id, str) or not _PROPERTY_ID.fullmatch(self.property_id):
            raise ProtocolValidationError("property_id is invalid")
        object.__setattr__(
            self,
            "label",
            clean_bounded_text(self.label, "property label", max_length=64),
        )
        if self.group not in {"dimensions", "state"}:
            raise ProtocolValidationError("property group is invalid")
        raw_value = (
            self.value.model_dump(mode="json")
            if isinstance(self.value, BooleanPropertyValue | QuantityPropertyValue)
            else self.value
        )
        object.__setattr__(self, "value", parse_property_value(raw_value))
        if isinstance(self.value, BooleanPropertyValue) and self.group != "state":
            raise ProtocolValidationError("boolean properties must use the state group")
        if isinstance(self.value, QuantityPropertyValue) and self.group != "dimensions":
            raise ProtocolValidationError("quantity properties must use the dimensions group")
        if self.source != "freecad_property" or self.confidence != "reported":
            raise ProtocolValidationError("property provenance is invalid")
        if self.editable is not False:
            raise ProtocolValidationError("inspection properties are not editable")

    @classmethod
    def model_validate(cls, payload: Any) -> TypedPropertyEntry:
        if isinstance(payload, cls):
            return payload
        mapping = ensure_mapping(payload, "TypedPropertyEntry")
        reject_unknown_fields(
            mapping,
            {"property_id", "label", "group", "value", "source", "confidence", "editable"},
            "TypedPropertyEntry",
        )
        return cls(
            property_id=require_string(mapping, "property_id", max_length=32),
            label=require_string(mapping, "label", max_length=64),
            group=require_string(mapping, "group"),  # type: ignore[arg-type]
            value=parse_property_value(mapping.get("value")),
            source=require_string(mapping, "source"),  # type: ignore[arg-type]
            confidence=require_string(mapping, "confidence"),  # type: ignore[arg-type]
            editable=require_bool(mapping, "editable"),  # type: ignore[arg-type]
        )

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {
            "property_id": self.property_id,
            "label": self.label,
            "group": self.group,
            "value": self.value.model_dump(mode=mode),
            "source": self.source,
            "confidence": self.confidence,
            "editable": self.editable,
        }


@dataclass(frozen=True)
class PropertyOmission:
    property_id: str
    reason: Literal["property_absent"] = "property_absent"

    def __post_init__(self) -> None:
        if not isinstance(self.property_id, str) or not _PROPERTY_ID.fullmatch(self.property_id):
            raise ProtocolValidationError("omission property_id is invalid")
        if self.reason != "property_absent":
            raise ProtocolValidationError("omission reason is invalid")

    @classmethod
    def model_validate(cls, payload: Any) -> PropertyOmission:
        if isinstance(payload, cls):
            return payload
        mapping = ensure_mapping(payload, "PropertyOmission")
        reject_unknown_fields(mapping, {"property_id", "reason"}, "PropertyOmission")
        return cls(
            property_id=require_string(mapping, "property_id", max_length=32),
            reason=require_string(mapping, "reason"),  # type: ignore[arg-type]
        )

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {"property_id": self.property_id, "reason": self.reason}


@dataclass(frozen=True)
class TargetedObjectInspection:
    document_id: DocumentSessionId
    object_id: ObjectSessionId
    snapshot_id: InspectionSnapshotId
    identity_session_id: IdentitySessionId
    internal_name: str
    label: str
    type_id: str
    capability: ObjectInspectionCapability
    properties: tuple[TypedPropertyEntry, ...]
    omissions: tuple[PropertyOmission, ...] = ()
    complete: Literal[True] = True
    truncated: Literal[False] = False
    ordering: Literal["property_id_ascending"] = TARGETED_INSPECTION_ORDERING
    inspection_scope: Literal["curated_type_registry"] = TARGETED_INSPECTION_SCOPE
    schema_version: Literal["targeted-object-inspection/0.1"] = (
        TARGETED_OBJECT_INSPECTION_SCHEMA_VERSION
    )

    def __post_init__(self) -> None:
        if self.schema_version != TARGETED_OBJECT_INSPECTION_SCHEMA_VERSION:
            raise ProtocolValidationError("unsupported targeted inspection schema version")
        object.__setattr__(self, "document_id", DocumentSessionId.model_validate(self.document_id))
        object.__setattr__(self, "object_id", ObjectSessionId.model_validate(self.object_id))
        object.__setattr__(
            self, "snapshot_id", InspectionSnapshotId.model_validate(self.snapshot_id)
        )
        object.__setattr__(
            self,
            "identity_session_id",
            IdentitySessionId.model_validate(self.identity_session_id),
        )
        object.__setattr__(
            self,
            "internal_name",
            clean_bounded_text(
                self.internal_name,
                "internal_name",
                max_length=MAX_INTERNAL_NAME_LENGTH,
            ),
        )
        object.__setattr__(
            self,
            "label",
            clean_bounded_text(self.label, "label", max_length=MAX_LABEL_LENGTH),
        )
        object.__setattr__(self, "type_id", clean_type_id(self.type_id))
        object.__setattr__(
            self, "capability", ObjectInspectionCapability.model_validate(self.capability)
        )
        properties = tuple(TypedPropertyEntry.model_validate(item) for item in self.properties)
        omissions = tuple(PropertyOmission.model_validate(item) for item in self.omissions)
        if len(properties) > MAX_TARGETED_PROPERTIES or len(omissions) > MAX_TARGETED_PROPERTIES:
            raise ProtocolValidationError("targeted property list exceeds limit")
        property_ids = tuple(item.property_id for item in properties)
        omission_ids = tuple(item.property_id for item in omissions)
        if property_ids != tuple(sorted(set(property_ids))):
            raise ProtocolValidationError("properties must be uniquely sorted")
        if omission_ids != tuple(sorted(set(omission_ids))):
            raise ProtocolValidationError("omissions must be uniquely sorted")
        if set(property_ids) & set(omission_ids):
            raise ProtocolValidationError("properties and omissions must be disjoint")
        groups = tuple(sorted({item.group for item in properties}))
        if self.capability.property_count != len(properties):
            raise ProtocolValidationError("capability property_count must match properties")
        if self.capability.supported_groups != groups:
            raise ProtocolValidationError("capability groups must match properties")
        if self.capability.classification == "metadata_only" and (properties or omissions):
            raise ProtocolValidationError("metadata-only results must not contain properties")
        if self.complete is not True or self.truncated is not False:
            raise ProtocolValidationError("targeted inspection must be complete and untruncated")
        if self.ordering != TARGETED_INSPECTION_ORDERING:
            raise ProtocolValidationError("targeted inspection ordering is invalid")
        if self.inspection_scope != TARGETED_INSPECTION_SCOPE:
            raise ProtocolValidationError("targeted inspection scope is invalid")
        object.__setattr__(self, "properties", properties)
        object.__setattr__(self, "omissions", omissions)

    @classmethod
    def model_validate(cls, payload: Any) -> TargetedObjectInspection:
        if isinstance(payload, cls):
            return payload
        mapping = ensure_mapping(payload, "TargetedObjectInspection")
        reject_unknown_fields(
            mapping,
            {
                "schema_version",
                "document_id",
                "object_id",
                "snapshot_id",
                "identity_session_id",
                "internal_name",
                "label",
                "type_id",
                "capability",
                "properties",
                "omissions",
                "complete",
                "truncated",
                "ordering",
                "inspection_scope",
            },
            "TargetedObjectInspection",
        )
        raw_properties = mapping.get("properties")
        raw_omissions = mapping.get("omissions")
        if not isinstance(raw_properties, list | tuple) or not isinstance(
            raw_omissions, list | tuple
        ):
            raise ProtocolValidationError("properties and omissions must be lists")
        return cls(
            schema_version=require_string(mapping, "schema_version"),  # type: ignore[arg-type]
            document_id=DocumentSessionId.model_validate(mapping.get("document_id")),
            object_id=ObjectSessionId.model_validate(mapping.get("object_id")),
            snapshot_id=InspectionSnapshotId.model_validate(mapping.get("snapshot_id")),
            identity_session_id=IdentitySessionId.model_validate(
                mapping.get("identity_session_id")
            ),
            internal_name=require_string(
                mapping, "internal_name", max_length=MAX_INTERNAL_NAME_LENGTH
            ),
            label=require_string(mapping, "label", max_length=MAX_LABEL_LENGTH),
            type_id=require_string(mapping, "type_id"),
            capability=ObjectInspectionCapability.model_validate(mapping.get("capability")),
            properties=tuple(TypedPropertyEntry.model_validate(item) for item in raw_properties),
            omissions=tuple(PropertyOmission.model_validate(item) for item in raw_omissions),
            complete=require_bool(mapping, "complete"),  # type: ignore[arg-type]
            truncated=require_bool(mapping, "truncated"),  # type: ignore[arg-type]
            ordering=require_string(mapping, "ordering"),  # type: ignore[arg-type]
            inspection_scope=require_string(mapping, "inspection_scope"),  # type: ignore[arg-type]
        )

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "document_id": str(self.document_id),
            "object_id": str(self.object_id),
            "snapshot_id": str(self.snapshot_id),
            "identity_session_id": str(self.identity_session_id),
            "internal_name": self.internal_name,
            "label": self.label,
            "type_id": self.type_id,
            "capability": self.capability.model_dump(mode=mode),
            "properties": [item.model_dump(mode=mode) for item in self.properties],
            "omissions": [item.model_dump(mode=mode) for item in self.omissions],
            "complete": self.complete,
            "truncated": self.truncated,
            "ordering": self.ordering,
            "inspection_scope": self.inspection_scope,
        }

    def model_dump_json(self) -> str:
        return json.dumps(self.model_dump(mode="json"), separators=(",", ":"))
