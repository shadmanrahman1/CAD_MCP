"""GUI-thread fixture and lifecycle service for the autonomous 006G smoke."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import FreeCAD  # type: ignore
import FreeCADGui  # type: ignore
import Part  # type: ignore
import Sketcher  # type: ignore
from OpenCADBridge import commands
from PySide import QtCore  # type: ignore


def _runtime_root() -> Path:
    value = os.environ.get("CADFORGE_006G_RUNTIME_ROOT", "")
    if not value or len(value) > 1024:
        raise RuntimeError("runtime root is unavailable")
    root = Path(value).absolute()
    if not root.is_dir() or not root.name.startswith("cadforge-006g-"):
        raise RuntimeError("runtime root is invalid")
    return root


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    temporary.replace(path)


def _lifecycle_diagnostic(target: Any) -> dict[str, Any]:
    coordinator = commands._get_coordinator()
    if coordinator is None:
        return {"coordinator_present": False}
    state = coordinator.state
    return {
        "coordinator_present": True,
        "object_lifecycle_available": bool(state.active and state.object_lifecycle_available),
        "live_record_count": len(state.object_lifecycle_records),
        "exact_live_record_count": sum(
            1 for record in state.object_lifecycle_records if record.object_ref() is target
        ),
        "tombstone_count": len(state.object_tombstones),
        "exact_tombstone_count": sum(
            1 for tombstone in state.object_tombstones if tombstone.object_ref() is target
        ),
        "pending_tombstone_count": sum(
            1 for tombstone in state.object_tombstones if tombstone.pending_recreate
        ),
        "recreate_candidate_count": len(state.object_recreate_candidates),
        "object_event_sequence": state.object_event_sequence,
    }


class _DeleteCallbackDiagnostic:
    def __init__(self, target: Any) -> None:
        self._target = target
        self.events: list[dict[str, Any]] = []
        self.overflow = False

    def _record(self, kind: str, object_proxy: Any) -> dict[str, Any] | None:
        if len(self.events) >= 32:
            self.overflow = True
            return None
        event = {"kind": kind, "exact_proxy": object_proxy is self._target}
        self.events.append(event)
        return event

    def slotCreatedObject(self, object_proxy: Any) -> None:  # noqa: N802
        self._record("created", object_proxy)

    def slotDeletedObject(self, object_proxy: Any) -> None:  # noqa: N802
        self._record("deleted", object_proxy)

    def slotChangedObject(self, object_proxy: Any, _property_name: Any) -> None:  # noqa: N802
        event = self._record("changed", object_proxy)
        if event is None:
            return
        try:
            document = object_proxy.Document
        except Exception:
            event["document_status"] = "raised"
            return
        event["document_status"] = "none" if document is None else "non_null"
        try:
            name = object_proxy.Name
        except Exception:
            event["name_status"] = "raised"
            return
        event["name_status"] = "string" if isinstance(name, str) else "other"
        if document is None:
            return
        try:
            documents = FreeCAD.listDocuments()
            event["document_live_status"] = (
                "exact"
                if isinstance(documents, dict)
                and any(candidate is document for candidate in documents.values())
                else "absent_or_invalid"
            )
        except Exception:
            event["document_live_status"] = "raised"
        try:
            lookup = getattr(document, "getObject", None)
        except Exception:
            event["lookup_status"] = "access_raised"
            return
        if not callable(lookup) or not isinstance(name, str):
            event["lookup_status"] = "unavailable"
            return
        try:
            found = lookup(name)
        except Exception:
            event["lookup_status"] = "call_raised"
            return
        if found is object_proxy:
            event["lookup_status"] = "exact"
        elif found is None:
            event["lookup_status"] = "none"
        else:
            event["lookup_status"] = "other"


def _state(document: Any) -> dict[str, Any]:
    objects = tuple(document.Objects)
    inspected: dict[str, Any] = {}
    for item in objects:
        if item.TypeId == "Part::Box":
            inspected[item.Name] = {
                "Height": float(item.Height.getValueAs("mm").Value),
                "Length": float(item.Length.getValueAs("mm").Value),
                "Width": float(item.Width.getValueAs("mm").Value),
            }
        elif item.TypeId == "Part::Cylinder":
            inspected[item.Name] = {
                "Angle": float(item.Angle.getValueAs("deg").Value),
                "Height": float(item.Height.getValueAs("mm").Value),
                "Radius": float(item.Radius.getValueAs("mm").Value),
            }
        elif item.TypeId == "PartDesign::Pad":
            inspected[item.Name] = {
                "Length": float(item.Length.getValueAs("mm").Value),
                "Midplane": bool(item.Midplane),
                "Reversed": bool(item.Reversed),
            }
    selection = tuple(item.Name for item in FreeCADGui.Selection.getSelection())
    visibility = {
        item.Name: bool(item.ViewObject.Visibility)
        for item in objects
        if getattr(item, "ViewObject", None) is not None
    }
    dependencies = {
        item.Name: {
            "incoming": sorted(link.Name for link in tuple(getattr(item, "InList", ()))),
            "outgoing": sorted(link.Name for link in tuple(getattr(item, "OutList", ()))),
        }
        for item in objects
    }
    try:
        workbench = str(FreeCADGui.activeWorkbench().name())
    except Exception:
        workbench = "unavailable"
    modified_state_reader = commands._create_gui_modified_state_reader(FreeCADGui)
    if modified_state_reader is None:
        raise RuntimeError("reviewed modified-state reader is unavailable")
    return {
        "active_document": document is FreeCAD.activeDocument(),
        "document_identity": {"name": document.Name, "label": document.Label},
        "object_count_order": [item.Name for item in objects],
        "object_metadata": [
            {"name": item.Name, "label": item.Label, "type_id": item.TypeId} for item in objects
        ],
        "inspected_scalars": inspected,
        "dependency_fingerprint": dependencies,
        "modified_state": modified_state_reader(document),
        "selection": list(selection),
        "visibility": visibility,
        "active_workbench": workbench,
    }


def _create_empty_document() -> Any:
    document = FreeCAD.newDocument("CadForge006G")
    document.Label = "CADForge 006G runtime fixture"
    FreeCAD.setActiveDocument(document.Name)
    return document


def _populate_fixtures(document: Any) -> None:
    box = document.addObject("Part::Box", "Box")
    box.Label = "Fixture Box"
    box.Length = 10.0
    box.Width = 20.0
    box.Height = 30.0
    cylinder = document.addObject("Part::Cylinder", "Cylinder")
    cylinder.Label = "Fixture Cylinder"
    cylinder.Radius = 5.0
    cylinder.Height = 25.0
    cylinder.Angle = 270.0
    unsupported = document.addObject("Part::Feature", "Unsupported")
    unsupported.Label = "Unsupported fixture"
    body = document.addObject("PartDesign::Body", "Body")
    body.Label = "Fixture Body"
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    points = (
        FreeCAD.Vector(0, 0, 0),
        FreeCAD.Vector(8, 0, 0),
        FreeCAD.Vector(8, 6, 0),
        FreeCAD.Vector(0, 6, 0),
    )
    for start, end in zip(points, (*points[1:], points[0]), strict=True):
        sketch.addGeometry(Part.LineSegment(start, end), False)
    sketch.addConstraint(Sketcher.Constraint("Horizontal", 0))
    sketch.addConstraint(Sketcher.Constraint("Vertical", 1))
    sketch.addConstraint(Sketcher.Constraint("Horizontal", 2))
    sketch.addConstraint(Sketcher.Constraint("Vertical", 3))
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sketch
    pad.Length = 12.0
    pad.Midplane = True
    pad.Reversed = False
    group = document.addObject("App::DocumentObjectGroup", "Group")
    group.Label = "Fixture Group"
    document.recompute()


def _quit() -> None:
    application = QtCore.QCoreApplication.instance()
    if application is not None:
        application.quit()


def _bootstrap() -> None:
    root = _runtime_root()
    before_active = FreeCAD.activeDocument() is not None
    started = commands.start_bridge_from_environment()
    server = commands._get_server()
    if not started.ok or server is None:
        _write_json(
            root / "startup-state.json",
            {"passed": False, "error": "bridge_start_failed"},
        )
        QtCore.QTimer.singleShot(0, _quit)
        return
    _write_json(
        root / "startup-state.json",
        {
            "passed": True,
            "active_document_before": before_active,
            "active_document_after_start": FreeCAD.activeDocument() is not None,
            "port": server.port,
            "bridge_version": "0.1.0",
            "protocol_version": "0.1",
            "token_persisted": False,
        },
    )
    document: Any | None = None
    last_sequence = 0
    timer = QtCore.QTimer()
    timer.setInterval(50)

    def handle_request() -> None:
        nonlocal document, last_sequence
        request_path = root / "action-request.json"
        if not request_path.is_file():
            return
        try:
            payload = json.loads(request_path.read_text(encoding="utf-8"))
            sequence = payload.get("sequence")
            action = payload.get("action")
            if type(sequence) is not int or sequence <= last_sequence or type(action) is not str:
                return
            last_sequence = sequence
            response: dict[str, Any] = {"sequence": sequence, "action": action, "passed": True}
            if action == "empty":
                document = _create_empty_document()
                response["state"] = _state(document)
            elif action == "populate" and document is not None:
                _populate_fixtures(document)
                response["state"] = _state(document)
                response["type_ids"] = [item.TypeId for item in document.Objects]
            elif action == "snapshot" and document is not None:
                response["state"] = _state(document)
            elif action == "label" and document is not None:
                document.getObject("Box").Label = "Fixture Box Renamed"
                response["label"] = document.getObject("Box").Label
            elif action == "delete" and document is not None:
                target = document.getObject("Cylinder")
                if target is None:
                    raise RuntimeError("delete_target_unavailable")
                diagnostic = _DeleteCallbackDiagnostic(target)
                FreeCAD.addDocumentObserver(diagnostic)
                try:
                    before = _lifecycle_diagnostic(target)
                    document.removeObject("Cylinder")
                    after_remove = _lifecycle_diagnostic(target)
                    document.recompute()
                    after_recompute = _lifecycle_diagnostic(target)
                finally:
                    FreeCAD.removeDocumentObserver(diagnostic)
                response["deleted"] = document.getObject("Cylinder") is None
                response["lifecycle_diagnostic"] = {
                    "before": before,
                    "after_remove": after_remove,
                    "after_recompute": after_recompute,
                    "events": diagnostic.events,
                    "event_overflow": diagnostic.overflow,
                }
            elif action == "recreate" and document is not None:
                replacement = document.addObject("Part::Cylinder", "Cylinder")
                replacement.Label = "Fixture Cylinder Recreated"
                replacement.Radius = 6.0
                replacement.Height = 26.0
                replacement.Angle = 180.0
                document.recompute()
                response["type_id"] = replacement.TypeId
            elif action == "restart":
                stopped = commands.stop_bridge()
                restarted = commands.start_bridge_from_environment()
                replacement_server = commands._get_server()
                if not stopped.ok or not restarted.ok or replacement_server is None:
                    raise RuntimeError("bridge_restart_failed")
                response["port"] = replacement_server.port
            elif action == "shutdown":
                stopped = commands.stop_bridge()
                response["passed"] = stopped.ok
                if document is not None:
                    FreeCAD.closeDocument(document.Name)
                    document = None
                _write_json(root / f"action-{sequence}.json", response)
                timer.stop()
                QtCore.QTimer.singleShot(0, _quit)
                return
            else:
                raise RuntimeError("unsupported_action")
            _write_json(root / f"action-{sequence}.json", response)
        except Exception:
            _write_json(
                root / f"action-{last_sequence}.json",
                {
                    "sequence": last_sequence,
                    "passed": False,
                    "error": "runtime_action_failed",
                },
            )

    timer.timeout.connect(handle_request)
    timer.start()
    application = QtCore.QCoreApplication.instance()
    if application is None:
        raise RuntimeError("FreeCAD Qt application is unavailable")
    application._cadforge_006g_timer = timer  # type: ignore[attr-defined]


try:
    _bootstrap()
except Exception:
    try:
        _write_json(
            _runtime_root() / "startup-state.json",
            {"passed": False, "error": "bootstrap_failed"},
        )
    finally:
        QtCore.QTimer.singleShot(0, _quit)
