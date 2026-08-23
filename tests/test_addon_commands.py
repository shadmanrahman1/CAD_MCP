from __future__ import annotations

import sys
import time
from types import ModuleType
from typing import Any, cast

import pytest
from opencad_freecad_adapter import BridgeClient, BridgeSettings
from opencad_protocol.dependency_inspection import DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD
from opencad_protocol.document import DOCUMENT_GET_ACTIVE_METHOD
from opencad_protocol.object_inspection import OBJECT_INSPECT_METHOD
from opencad_protocol.object_listing import DOCUMENT_LIST_OBJECTS_METHOD
from OpenCADBridge import InitGui, commands
from OpenCADBridge.document_lifecycle import (
    DocumentLifecycleTracker,
    FreeCADDocumentObserverBinding,
)
from OpenCADBridge.gui_dispatcher import (
    DispatcherRuntime,
    DispatcherRuntimeMetadata,
    DispatchOperation,
    MainThreadDispatcher,
)
from OpenCADBridge.identity_session import IdentitySession, IdentitySessionError


class FakeConsole:
    def __init__(self) -> None:
        self.messages: list[str] = []
        self.errors: list[str] = []

    def PrintMessage(self, message: str) -> None:  # noqa: N802 - FreeCAD API name.
        self.messages.append(message)

    def PrintError(self, message: str) -> None:  # noqa: N802 - FreeCAD API name.
        self.errors.append(message)


class FakeFreeCAD:
    Console = FakeConsole()
    observers: list[object] = []

    @staticmethod
    def Version() -> tuple[str, str, str]:
        return ("1", "0", "2")

    @classmethod
    def addDocumentObserver(cls, observer: object) -> None:  # noqa: N802
        cls.observers.append(observer)

    @classmethod
    def removeDocumentObserver(cls, observer: object) -> None:  # noqa: N802
        if observer in cls.observers:
            cls.observers.remove(observer)


class FakePart:
    OCC_VERSION = "7.8.1"


class _IdentityDocument:
    pass


class FakeGui:
    def __init__(self) -> None:
        self.commands: dict[str, object] = {}
        self.command_calls: list[str] = []
        self.menus: list[tuple[str, list[str]]] = []
        self.toolbars: list[tuple[str, list[str]]] = []

    def addCommand(self, name: str, command: object) -> None:  # noqa: N802
        self.command_calls.append(name)
        self.commands[name] = command

    def appendMenu(self, name: str, commands_: list[str]) -> None:  # noqa: N802
        self.menus.append((name, list(commands_)))

    def appendToolbar(self, name: str, commands_: list[str]) -> None:  # noqa: N802
        self.toolbars.append((name, list(commands_)))


class _FakeQMdiArea:
    def __init__(self, active_subwindow: object | None) -> None:
        self._active_subwindow = active_subwindow

    def activeSubWindow(self) -> object | None:  # noqa: N802
        return self._active_subwindow


class _FakeMainWindow:
    def __init__(self, mdi_areas: list[object]) -> None:
        self._mdi_areas = mdi_areas

    def findChildren(self, _kind: type[object]) -> list[object]:  # noqa: N802
        return self._mdi_areas


class _FakeActiveWidget:
    def __init__(self, graphics_view: object) -> None:
        self._graphics_view = graphics_view

    def isAncestorOf(self, candidate: object) -> bool:  # noqa: N802
        return candidate is self._graphics_view


class _FakeSubwindow:
    def __init__(
        self,
        widget: object | None,
        modified: object = True,
        *,
        raises: bool = False,
    ) -> None:
        self._widget = widget
        self._modified = modified
        self._raises = raises

    def widget(self) -> object | None:
        return self._widget

    def isWindowModified(self) -> object:  # noqa: N802
        if self._raises:
            raise RuntimeError("private modified-state failure")
        return self._modified


class _FakeSubwindowWithoutModified:
    def __init__(self, widget: object) -> None:
        self._widget = widget

    def widget(self) -> object:
        return self._widget


class _FakeActiveView:
    def __init__(self, graphics_view: object) -> None:
        self._graphics_view = graphics_view

    def graphicsView(self) -> object:  # noqa: N802
        return self._graphics_view


class _FakeGuiDocument:
    def __init__(self, document: object, active_view: object) -> None:
        self.Document = document
        self._active_view = active_view

    def activeView(self) -> object:  # noqa: N802
        return self._active_view


class _ModifiedStateGui:
    def __init__(self, gui_document: object | None, mdi_areas: list[object]) -> None:
        self._gui_document = gui_document
        self._main_window = _FakeMainWindow(mdi_areas)

    def activeDocument(self) -> object | None:  # noqa: N802
        return self._gui_document

    def getMainWindow(self) -> _FakeMainWindow:  # noqa: N802
        return self._main_window


class CommandRuntime:
    def __init__(self) -> None:
        self.close_count = 0

    def runtime(self) -> DispatcherRuntime:
        return DispatcherRuntime(
            emit=lambda: None,
            is_gui_thread=lambda: False,
            metadata=lambda: DispatcherRuntimeMetadata(
                freecad_version="1.1.1",
                python_version="3.11.14",
                pyside_version="6.8.3",
                qt_version="6.8.3",
            ),
            close=self.close,
        )

    def close(self) -> None:
        self.close_count += 1


def make_started_dispatcher(
    operations: dict[str, DispatchOperation] | None = None,
) -> MainThreadDispatcher:
    runtime = CommandRuntime()
    dispatcher = MainThreadDispatcher(operations=operations)
    dispatcher.attach_runtime(runtime.runtime())
    dispatcher.start()
    return dispatcher


def teardown_function() -> None:
    commands.stop_bridge()
    FakeFreeCAD.observers.clear()


def _install_fake_pyside(monkeypatch) -> None:
    pyside = ModuleType("PySide")
    qt_widgets = ModuleType("PySide.QtWidgets")
    qt_widgets.QMdiArea = _FakeQMdiArea  # type: ignore[attr-defined]
    pyside.QtWidgets = qt_widgets  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "PySide", pyside)


def test_gui_modified_state_reader_binds_window_to_exact_app_document(monkeypatch) -> None:
    _install_fake_pyside(monkeypatch)
    document = object()
    graphics_view = object()
    active_widget = _FakeActiveWidget(graphics_view)
    subwindow = _FakeSubwindow(active_widget, modified=True)
    gui_document = _FakeGuiDocument(document, _FakeActiveView(graphics_view))
    reader = commands._create_gui_modified_state_reader(
        _ModifiedStateGui(gui_document, [_FakeQMdiArea(subwindow)])
    )

    assert reader is not None
    assert reader(document) is True

    with pytest.raises(RuntimeError, match="does not match"):
        reader(object())


@pytest.mark.parametrize(
    "mode",
    [
        "no_active_gui_document",
        "no_mdi_area",
        "multiple_mdi_areas",
        "no_active_subwindow",
        "no_active_widget",
        "mismatched_active_widget",
        "missing_graphics_view_api",
        "missing_modified_api",
        "non_boolean_modified_state",
        "raising_modified_getter",
    ],
)
def test_gui_modified_state_reader_fails_closed_for_unavailable_qt_state(
    monkeypatch,
    mode: str,
) -> None:
    _install_fake_pyside(monkeypatch)
    document = object()
    graphics_view = object()
    gui_document: object | None = _FakeGuiDocument(
        document,
        object() if mode == "missing_graphics_view_api" else _FakeActiveView(graphics_view),
    )
    linked_widget = _FakeActiveWidget(graphics_view)
    subwindow: object | None = _FakeSubwindow(linked_widget)
    mdi_areas: list[object] = [_FakeQMdiArea(subwindow)]

    if mode == "no_active_gui_document":
        gui_document = None
    elif mode == "no_mdi_area":
        mdi_areas = []
    elif mode == "multiple_mdi_areas":
        mdi_areas.append(_FakeQMdiArea(subwindow))
    elif mode == "no_active_subwindow":
        mdi_areas = [_FakeQMdiArea(None)]
    elif mode == "no_active_widget":
        mdi_areas = [_FakeQMdiArea(_FakeSubwindow(None))]
    elif mode == "mismatched_active_widget":
        mdi_areas = [_FakeQMdiArea(_FakeSubwindow(_FakeActiveWidget(object())))]
    elif mode == "missing_modified_api":
        mdi_areas = [_FakeQMdiArea(_FakeSubwindowWithoutModified(linked_widget))]
    elif mode == "non_boolean_modified_state":
        mdi_areas = [_FakeQMdiArea(_FakeSubwindow(linked_widget, modified="yes"))]
    elif mode == "raising_modified_getter":
        mdi_areas = [_FakeQMdiArea(_FakeSubwindow(linked_widget, raises=True))]

    reader = commands._create_gui_modified_state_reader(_ModifiedStateGui(gui_document, mdi_areas))

    assert reader is not None
    with pytest.raises((AttributeError, RuntimeError)):
        reader(document)


def test_start_bridge_requires_nonblank_token(monkeypatch) -> None:
    monkeypatch.delenv("OPENCAD_BRIDGE_TOKEN", raising=False)

    result = commands.start_bridge_from_environment(
        freecad_module=FakeFreeCAD,
        part_module=FakePart,
    )

    assert result.ok is False
    assert "token" in result.message.lower()


def test_start_constructs_runtime_snapshot_before_listener(monkeypatch) -> None:
    monkeypatch.setenv("OPENCAD_BRIDGE_TOKEN", "command-token")
    monkeypatch.setenv("OPENCAD_BRIDGE_PORT", "0")

    result = commands.start_bridge_from_environment(
        freecad_module=FakeFreeCAD,
        part_module=FakePart,
    )

    assert result.ok is True
    assert commands._SERVER is not None

    status = BridgeClient(
        BridgeSettings(
            port=commands._SERVER.port,
            session_token="command-token",
            timeout_seconds=1,
        )
    ).get_connection_status()
    assert status.status == "connected"
    assert status.freecad_version == "1.0.2"
    assert status.occt_version == "7.8.1"


def test_runtime_metadata_failure_cannot_report_connected(monkeypatch) -> None:
    monkeypatch.setenv("OPENCAD_BRIDGE_TOKEN", "command-token")
    monkeypatch.setenv("OPENCAD_BRIDGE_PORT", "0")

    result = commands.start_bridge_from_environment(
        freecad_module=None,
        part_module=FakePart,
    )

    assert result.ok is False
    assert commands._SERVER is None


class FakePartMissingOcc:
    OCC_VERSION = ""


class FakePartUnknownOcc:
    OCC_VERSION = "unknown"


class FakeFreeCADBlankVersion:
    @staticmethod
    def Version() -> tuple[str, str, str]:
        return ("", "", "")


class FakeFreeCADUnknownVersion:
    @staticmethod
    def Version() -> tuple[str, str, str]:
        return ("unknown", "0", "0")


class FakeFreeCADMalformedVersion:
    @staticmethod
    def Version() -> tuple[str, str, str]:
        return ("1", "beta", "2")


@pytest.mark.parametrize(
    ("freecad_module", "part_module"),
    [
        (FakeFreeCADBlankVersion, FakePart),
        (FakeFreeCADUnknownVersion, FakePart),
        (FakeFreeCADMalformedVersion, FakePart),
        (FakeFreeCAD, FakePartMissingOcc),
        (FakeFreeCAD, FakePartUnknownOcc),
    ],
)
def test_invalid_runtime_metadata_cannot_start_bridge(
    monkeypatch,
    freecad_module: object,
    part_module: object,
) -> None:
    monkeypatch.setenv("OPENCAD_BRIDGE_TOKEN", "command-token")
    monkeypatch.setenv("OPENCAD_BRIDGE_PORT", "0")

    result = commands.start_bridge_from_environment(
        freecad_module=freecad_module,
        part_module=part_module,
    )

    assert result.ok is False
    assert commands._SERVER is None


def test_duplicate_start_and_repeated_stop_are_safe(monkeypatch) -> None:
    monkeypatch.setenv("OPENCAD_BRIDGE_TOKEN", "command-token")
    monkeypatch.setenv("OPENCAD_BRIDGE_PORT", "0")

    first = commands.start_bridge_from_environment(
        freecad_module=FakeFreeCAD,
        part_module=FakePart,
    )
    second = commands.start_bridge_from_environment(
        freecad_module=FakeFreeCAD,
        part_module=FakePart,
    )
    first_stop = commands.stop_bridge()
    second_stop = commands.stop_bridge()

    assert first.ok is True
    assert second.ok is True
    assert "already" in second.message.lower()
    assert first_stop.ok is True
    assert second_stop.ok is True


def test_commands_register_with_freecad_gui() -> None:
    fake_gui = FakeGui()

    commands.register_commands(fake_gui)

    assert "OpenCAD_StartBridge" in fake_gui.commands
    assert "OpenCAD_StopBridge" in fake_gui.commands


def test_workbench_initialize_is_idempotent(monkeypatch) -> None:
    fake_gui = FakeGui()
    monkeypatch.setitem(sys.modules, "FreeCADGui", fake_gui)

    workbench = InitGui.OpenCADBridgeWorkbench()
    workbench.appendMenu = fake_gui.appendMenu
    workbench.appendToolbar = fake_gui.appendToolbar
    workbench.Initialize()
    workbench.Initialize()

    assert fake_gui.command_calls == ["OpenCAD_StartBridge", "OpenCAD_StopBridge"]
    assert fake_gui.menus == [("OpenCAD", ["OpenCAD_StartBridge", "OpenCAD_StopBridge"])]
    assert fake_gui.toolbars == [("OpenCAD", ["OpenCAD_StartBridge", "OpenCAD_StopBridge"])]


def test_invalid_host_is_rejected(monkeypatch) -> None:
    monkeypatch.setenv("OPENCAD_BRIDGE_TOKEN", "command-token")
    monkeypatch.setenv("OPENCAD_BRIDGE_HOST", "localhost")

    result = commands.start_bridge_from_environment(
        freecad_module=FakeFreeCAD,
        part_module=FakePart,
    )

    assert result.ok is False
    assert "127.0.0.1" in result.message


def test_reload_like_state_keeps_running_server_stoppable(monkeypatch) -> None:
    monkeypatch.setenv("OPENCAD_BRIDGE_TOKEN", "command-token")
    monkeypatch.setenv("OPENCAD_BRIDGE_PORT", "0")

    first = commands.start_bridge_from_environment(
        freecad_module=FakeFreeCAD,
        part_module=FakePart,
    )
    assert first.ok is True
    assert commands._SERVER is not None
    running_port = commands._SERVER.port

    commands._SERVER = None
    second = commands.start_bridge_from_environment(
        freecad_module=FakeFreeCAD,
        part_module=FakePart,
    )

    assert second.ok is True
    assert "already" in second.message.lower()
    assert commands._SERVER is not None
    assert commands._SERVER.port == running_port
    assert commands.stop_bridge().ok is True


def test_partial_start_failure_does_not_mark_server_running(monkeypatch) -> None:
    class FailingServer:
        def __init__(self, *_args, **_kwargs) -> None:
            self.stopped = False

        def start(self) -> None:
            raise RuntimeError("boom")

        def stop(self) -> None:
            self.stopped = True

    monkeypatch.setenv("OPENCAD_BRIDGE_TOKEN", "command-token")
    monkeypatch.setenv("OPENCAD_BRIDGE_PORT", "0")
    monkeypatch.setattr(commands, "OpenCADBridgeServer", FailingServer)

    result = commands.start_bridge_from_environment(
        freecad_module=FakeFreeCAD,
        part_module=FakePart,
    )

    assert result.ok is False
    assert commands._SERVER is None
    assert commands._get_identity_session() is None
    assert commands._get_lifecycle_binding() is None
    assert FakeFreeCAD.observers == []


def test_command_stop_start_uses_fresh_dispatcher_generation(monkeypatch) -> None:
    monkeypatch.setenv("OPENCAD_BRIDGE_TOKEN", "command-token")
    monkeypatch.setenv("OPENCAD_BRIDGE_PORT", "0")
    created: list[MainThreadDispatcher] = []

    def factory(operations: dict[str, DispatchOperation]) -> MainThreadDispatcher:
        dispatcher = make_started_dispatcher(operations)
        created.append(dispatcher)
        return dispatcher

    first = commands.start_bridge_from_environment(
        freecad_module=FakeFreeCAD,
        part_module=FakePart,
        dispatcher_factory=factory,
    )
    first_stop = commands.stop_bridge()
    second = commands.start_bridge_from_environment(
        freecad_module=FakeFreeCAD,
        part_module=FakePart,
        dispatcher_factory=factory,
    )
    second_stop = commands.stop_bridge()

    assert first.ok is True
    assert first_stop.ok is True
    assert second.ok is True
    assert second_stop.ok is True
    assert len(created) == 2
    assert created[0] is not created[1]
    assert created[0].generation_id != created[1].generation_id


def test_command_start_stop_owns_fresh_identity_session_and_static_operation(
    monkeypatch,
) -> None:
    monkeypatch.setenv("OPENCAD_BRIDGE_TOKEN", "command-token")
    monkeypatch.setenv("OPENCAD_BRIDGE_PORT", "0")
    operation_sets: list[set[str]] = []

    def factory(operations: dict[str, DispatchOperation]) -> MainThreadDispatcher:
        operation_sets.append(set(operations))
        return make_started_dispatcher(operations)

    first = commands.start_bridge_from_environment(
        freecad_module=FakeFreeCAD,
        part_module=FakePart,
        dispatcher_factory=factory,
    )
    first_identity = commands._get_identity_session()
    first_coordinator = commands._get_coordinator()
    assert first_identity is not None
    assert first_coordinator is not None
    first_identity_id = first_identity.identity_session_id
    commands.stop_bridge()

    second = commands.start_bridge_from_environment(
        freecad_module=FakeFreeCAD,
        part_module=FakePart,
        dispatcher_factory=factory,
    )
    second_identity = commands._get_identity_session()
    second_coordinator = commands._get_coordinator()
    assert second_identity is not None
    assert second_coordinator is not None

    assert first.ok is True
    assert second.ok is True
    assert first_identity.is_active is False
    assert first_coordinator.state.active is False
    assert second_coordinator is not first_coordinator
    assert second_identity.identity_session_id != first_identity_id
    assert operation_sets == [
        {
            DOCUMENT_GET_ACTIVE_METHOD,
            DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD,
            DOCUMENT_LIST_OBJECTS_METHOD,
            OBJECT_INSPECT_METHOD,
        },
        {
            DOCUMENT_GET_ACTIVE_METHOD,
            DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD,
            DOCUMENT_LIST_OBJECTS_METHOD,
            OBJECT_INSPECT_METHOD,
        },
    ]


def test_document_observer_attaches_detaches_and_old_callback_is_generation_isolated(
    monkeypatch,
) -> None:
    monkeypatch.setenv("OPENCAD_BRIDGE_TOKEN", "command-token")
    monkeypatch.setenv("OPENCAD_BRIDGE_PORT", "0")

    first = commands.start_bridge_from_environment(
        freecad_module=FakeFreeCAD,
        part_module=FakePart,
        dispatcher_factory=make_started_dispatcher,
    )
    first_binding = commands._get_lifecycle_binding()
    assert first.ok is True
    assert first_binding is not None
    assert first_binding.is_attached is True
    assert len(FakeFreeCAD.observers) == 1
    old_observer = FakeFreeCAD.observers[0]
    commands.stop_bridge()
    assert first_binding.is_attached is False
    assert FakeFreeCAD.observers == []

    second = commands.start_bridge_from_environment(
        freecad_module=FakeFreeCAD,
        part_module=FakePart,
        dispatcher_factory=make_started_dispatcher,
    )
    second_identity = commands._get_identity_session()
    second_binding = commands._get_lifecycle_binding()
    document = _IdentityDocument()
    assert second.ok is True
    assert second_identity is not None
    assert second_binding is not None
    first_id, _ = second_identity.resolve_document_snapshot(document, (document,))

    cast(Any, old_observer).slotDeletedDocument(document)
    second_id, _ = second_identity.resolve_document_snapshot(document, (document,))

    assert first_id == second_id
    assert second_binding.is_attached is True
    assert len(FakeFreeCAD.observers) == 1


def test_failed_server_stop_still_detaches_observer_and_clears_strong_identity() -> None:
    class _NoWeakReferenceDocument:
        __slots__ = ()

    class _FailingServer:
        def stop(self) -> None:
            raise RuntimeError("private shutdown detail")

    class _RecordingDispatcher:
        def __init__(self) -> None:
            self.stopped = False

        def stop(self) -> None:
            self.stopped = True

    tracker = DocumentLifecycleTracker()
    binding = FreeCADDocumentObserverBinding(FakeFreeCAD, tracker)
    assert binding.attach() is True
    identity = IdentitySession(lifecycle_tracker=tracker)
    document = _NoWeakReferenceDocument()
    identity.resolve_document_snapshot(document, (document,))
    dispatcher = _RecordingDispatcher()

    commands._set_server(cast(Any, _FailingServer()))
    commands._set_dispatcher(cast(Any, dispatcher))
    commands._set_identity_session(identity)
    commands._set_lifecycle_binding(binding)
    result = commands.stop_bridge()

    assert result.ok is False
    assert result.message == "OpenCAD bridge cleanup failed."
    assert dispatcher.stopped is True
    assert binding.is_attached is False
    assert identity.is_active is False
    assert FakeFreeCAD.observers == []
    assert commands._get_server() is None
    assert commands._get_dispatcher() is None
    assert commands._get_identity_session() is None
    assert commands._get_lifecycle_binding() is None


def test_dispatcher_and_server_stop_failures_still_clear_all_runtime_state() -> None:
    class _NoWeakReferenceDocument:
        __slots__ = ()

    class _FailingRuntime:
        def __init__(self) -> None:
            self.stop_calls = 0

        def stop(self) -> None:
            self.stop_calls += 1
            raise RuntimeError("private shutdown detail")

    tracker = DocumentLifecycleTracker()
    binding = FreeCADDocumentObserverBinding(FakeFreeCAD, tracker)
    assert binding.attach() is True
    identity = IdentitySession(lifecycle_tracker=tracker)
    document = _NoWeakReferenceDocument()
    identity.resolve_document_snapshot(document, (document,))
    server = _FailingRuntime()
    dispatcher = _FailingRuntime()

    commands._set_server(cast(Any, server))
    commands._set_dispatcher(cast(Any, dispatcher))
    commands._set_identity_session(identity)
    commands._set_lifecycle_binding(binding)
    result = commands.stop_bridge()
    repeated = commands.stop_bridge()

    assert result == commands.CommandResult(False, "OpenCAD bridge cleanup failed.")
    assert repeated == commands.CommandResult(True, "OpenCAD bridge is not running.")
    assert server.stop_calls == 1
    assert dispatcher.stop_calls == 1
    assert binding.is_attached is False
    assert identity.is_active is False
    assert FakeFreeCAD.observers == []
    assert commands._get_server() is None
    assert commands._get_dispatcher() is None
    assert commands._get_identity_session() is None
    assert commands._get_lifecycle_binding() is None


def test_missing_observer_api_keeps_bridge_running_but_identity_fails_closed(
    monkeypatch,
) -> None:
    class FreeCADWithoutObserver:
        @staticmethod
        def Version() -> tuple[str, str, str]:
            return ("1", "1", "1")

    monkeypatch.setenv("OPENCAD_BRIDGE_TOKEN", "command-token")
    monkeypatch.setenv("OPENCAD_BRIDGE_PORT", "0")
    result = commands.start_bridge_from_environment(
        freecad_module=FreeCADWithoutObserver,
        part_module=FakePart,
        dispatcher_factory=make_started_dispatcher,
    )
    identity = commands._get_identity_session()
    binding = commands._get_lifecycle_binding()
    assert result.ok is True
    assert identity is not None
    assert binding is not None
    assert binding.is_attached is False

    document = _IdentityDocument()
    with pytest.raises(IdentitySessionError) as exc_info:
        identity.resolve_document_snapshot(document, (document,))

    assert exc_info.value.message_code == "identity_lifecycle_unavailable"


def test_rapid_start_stop_start_is_bounded_and_safe(monkeypatch) -> None:
    monkeypatch.setenv("OPENCAD_BRIDGE_TOKEN", "command-token")
    monkeypatch.setenv("OPENCAD_BRIDGE_PORT", "0")

    started = time.monotonic()
    first = commands.start_bridge_from_environment(
        freecad_module=FakeFreeCAD,
        part_module=FakePart,
        dispatcher_factory=make_started_dispatcher,
    )
    first_stop = commands.stop_bridge()
    second = commands.start_bridge_from_environment(
        freecad_module=FakeFreeCAD,
        part_module=FakePart,
        dispatcher_factory=make_started_dispatcher,
    )
    second_stop = commands.stop_bridge()
    elapsed = time.monotonic() - started

    assert first.ok is True
    assert first_stop.ok is True
    assert second.ok is True
    assert second_stop.ok is True
    assert elapsed < 2
