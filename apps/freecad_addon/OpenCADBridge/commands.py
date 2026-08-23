"""FreeCAD GUI commands for starting and stopping the OpenCAD bridge."""

from __future__ import annotations

import atexit
import builtins
import contextlib
import os
import platform
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

try:  # pragma: no cover - real modules are available only inside FreeCAD.
    import FreeCAD  # type: ignore
except ImportError:  # pragma: no cover
    FreeCAD = None  # type: ignore

try:  # pragma: no cover - real modules are available only inside FreeCAD.
    import FreeCADGui  # type: ignore
except ImportError:  # pragma: no cover
    FreeCADGui = None  # type: ignore

try:
    from .bridge_server import (
        DEFAULT_BRIDGE_HOST,
        DEFAULT_BRIDGE_PORT,
        BridgeServerConfig,
        OpenCADBridgeServer,
    )
    from .dependency_graph_adapter import (
        create_document_get_dependency_graph_operation,
    )
    from .document_lifecycle import (
        DocumentLifecycleTracker,
        FreeCADLifecycleObserverBinding,
    )
    from .generation_state import BridgeGenerationStateCoordinator
    from .gui_dispatcher import DispatchOperation, MainThreadDispatcher, create_qt_dispatcher
    from .identity_session import IdentitySession
    from .object_listing_adapter import create_document_list_objects_operation
    from .readonly_adapter import create_document_get_active_operation
    from .targeted_object_adapter import create_object_inspect_operation
except ImportError:  # Staged FreeCAD add-on imports modules from its root directory.
    from bridge_server import (  # type: ignore
        DEFAULT_BRIDGE_HOST,
        DEFAULT_BRIDGE_PORT,
        BridgeServerConfig,
        OpenCADBridgeServer,
    )
    from dependency_graph_adapter import (  # type: ignore
        create_document_get_dependency_graph_operation,
    )
    from document_lifecycle import (  # type: ignore
        DocumentLifecycleTracker,
        FreeCADLifecycleObserverBinding,
    )
    from generation_state import BridgeGenerationStateCoordinator  # type: ignore
    from gui_dispatcher import (  # type: ignore
        DispatchOperation,
        MainThreadDispatcher,
        create_qt_dispatcher,
    )
    from identity_session import IdentitySession  # type: ignore
    from object_listing_adapter import create_document_list_objects_operation  # type: ignore
    from readonly_adapter import create_document_get_active_operation  # type: ignore
    from targeted_object_adapter import create_object_inspect_operation  # type: ignore

from opencad_protocol.dependency_inspection import DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD
from opencad_protocol.document import DOCUMENT_GET_ACTIVE_METHOD
from opencad_protocol.handshake import BridgeHandshakeResult
from opencad_protocol.object_inspection import OBJECT_INSPECT_METHOD
from opencad_protocol.object_listing import DOCUMENT_LIST_OBJECTS_METHOD
from opencad_protocol.validation import ProtocolValidationError
from opencad_protocol.version import BRIDGE_VERSION, PROTOCOL_VERSION

_SERVER: OpenCADBridgeServer | None = None
_STATE_ATTR = "_opencad_bridge_server"
_DISPATCHER_ATTR = "_opencad_bridge_dispatcher"
_IDENTITY_ATTR = "_opencad_bridge_identity_session"
_LIFECYCLE_ATTR = "_opencad_bridge_document_lifecycle_binding"
_COORDINATOR_ATTR = "_opencad_bridge_generation_state_coordinator"
_REGISTERED_ATTR = "_opencad_bridge_registered_commands"


@dataclass(frozen=True)
class CommandResult:
    ok: bool
    message: str


class RuntimeUnavailableError(RuntimeError):
    """Raised when a real FreeCAD runtime cannot be confirmed."""


def _create_gui_modified_state_reader(
    freecad_gui_module: Any | None,
) -> Callable[[Any], bool] | None:
    if freecad_gui_module is None:
        return None

    def read_modified_state(_document: Any) -> bool:
        from PySide import QtWidgets  # type: ignore

        active_gui_document = freecad_gui_module.activeDocument()
        if active_gui_document is None or active_gui_document.Document is not _document:
            raise RuntimeError("FreeCAD active GUI document does not match")
        active_view = active_gui_document.activeView()
        graphics_view = active_view.graphicsView()

        main_window = freecad_gui_module.getMainWindow()
        mdi_areas = main_window.findChildren(QtWidgets.QMdiArea)
        if len(mdi_areas) != 1:
            raise RuntimeError("FreeCAD MDI area is unavailable")
        active_window = mdi_areas[0].activeSubWindow()
        if active_window is None:
            raise RuntimeError("FreeCAD active document window is unavailable")
        active_widget = active_window.widget()
        if active_widget is None or not (
            active_widget is graphics_view or active_widget.isAncestorOf(graphics_view)
        ):
            raise RuntimeError("FreeCAD active document view does not match")
        value = active_window.isWindowModified()
        if not isinstance(value, bool):
            raise RuntimeError("FreeCAD modified state is unavailable")
        return value

    return read_modified_state


def collect_runtime_snapshot(
    *,
    session_id: str,
    freecad_module: Any | None = None,
    part_module: Any | None = None,
) -> BridgeHandshakeResult:
    freecad_runtime = freecad_module if freecad_module is not None else FreeCAD
    if freecad_runtime is None:
        raise RuntimeUnavailableError("A valid FreeCAD runtime was not confirmed.")

    part_runtime = part_module
    if part_runtime is None:
        try:
            import Part as part_runtime  # type: ignore
        except ImportError as exc:
            raise RuntimeUnavailableError("A valid OCCT runtime was not confirmed.") from exc

    version = freecad_runtime.Version()
    if not isinstance(version, list | tuple) or len(version) < 3:
        raise RuntimeUnavailableError("FreeCAD version metadata is unavailable.")
    freecad_version = ".".join(str(part) for part in version[:3])
    occt_version = str(getattr(part_runtime, "OCC_VERSION", ""))
    if not freecad_version or not occt_version:
        raise RuntimeUnavailableError("OCCT version metadata is unavailable.")

    try:
        return BridgeHandshakeResult(
            protocol_version=PROTOCOL_VERSION,
            bridge_version=BRIDGE_VERSION,
            freecad_version=freecad_version,
            python_version=platform.python_version(),
            occt_version=occt_version,
            session_id=session_id,
            capabilities=("health", "document_read", "targeted_object_inspection"),
        )
    except ProtocolValidationError as exc:
        raise RuntimeUnavailableError(str(exc)) from exc


def start_bridge_from_environment(
    *,
    freecad_module: Any | None = None,
    part_module: Any | None = None,
    dispatcher_factory: (
        Callable[[dict[str, DispatchOperation]], MainThreadDispatcher] | None
    ) = None,
) -> CommandResult:
    global _SERVER

    if _get_server() is not None:
        return CommandResult(ok=True, message="OpenCAD bridge is already running.")

    stale_dispatcher = _get_dispatcher()
    if stale_dispatcher is not None:
        _set_dispatcher(None)
        stale_dispatcher.stop()
    stale_lifecycle_binding = _get_lifecycle_binding()
    if stale_lifecycle_binding is not None:
        _set_lifecycle_binding(None)
        stale_lifecycle_binding.detach()
    stale_identity_session = _get_identity_session()
    if stale_identity_session is not None:
        _set_identity_session(None)
        stale_identity_session.clear()
    stale_coordinator = _get_coordinator()
    if stale_coordinator is not None:
        _set_coordinator(None)
        if stale_identity_session is None:
            stale_coordinator.clear()

    token = os.environ.get("OPENCAD_BRIDGE_TOKEN", "").strip()
    if not token:
        return CommandResult(ok=False, message="OPENCAD_BRIDGE_TOKEN is required.")

    host = os.environ.get("OPENCAD_BRIDGE_HOST", DEFAULT_BRIDGE_HOST)
    server: OpenCADBridgeServer | None = None
    dispatcher: MainThreadDispatcher | None = None
    identity_session: IdentitySession | None = None
    lifecycle_binding: FreeCADLifecycleObserverBinding | None = None
    coordinator: BridgeGenerationStateCoordinator | None = None
    try:
        port = int(os.environ.get("OPENCAD_BRIDGE_PORT", str(DEFAULT_BRIDGE_PORT)))
        config = BridgeServerConfig(host=host, port=port, session_token=token)
        snapshot = collect_runtime_snapshot(
            session_id=config.session_id,
            freecad_module=freecad_module,
            part_module=part_module,
        )
        freecad_runtime = freecad_module if freecad_module is not None else FreeCAD
        if freecad_runtime is None:
            raise RuntimeUnavailableError("A valid FreeCAD runtime was not confirmed.")
        coordinator = BridgeGenerationStateCoordinator()
        lifecycle_tracker = DocumentLifecycleTracker(coordinator=coordinator)
        lifecycle_binding = FreeCADLifecycleObserverBinding(
            freecad_runtime,
            lifecycle_tracker,
        )
        lifecycle_binding.attach()
        identity_session = IdentitySession(lifecycle_tracker=lifecycle_tracker)
        modified_state_reader = _create_gui_modified_state_reader(FreeCADGui)
        operations = {
            DOCUMENT_GET_ACTIVE_METHOD: create_document_get_active_operation(
                freecad_runtime,
                identity_session,
                modified_state_reader,
            ),
            DOCUMENT_LIST_OBJECTS_METHOD: create_document_list_objects_operation(
                freecad_runtime,
                identity_session,
                lifecycle_tracker,
                modified_state_reader,
            ),
            DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD: (
                create_document_get_dependency_graph_operation(
                    freecad_runtime,
                    identity_session,
                    lifecycle_tracker,
                    modified_state_reader,
                )
            ),
            OBJECT_INSPECT_METHOD: create_object_inspect_operation(
                freecad_runtime,
                identity_session,
                lifecycle_tracker,
            ),
        }
        if dispatcher_factory is not None:
            dispatcher = dispatcher_factory(operations)
        elif FreeCADGui is not None:
            dispatcher = create_qt_dispatcher(operations=operations)
        server = OpenCADBridgeServer(config, runtime_snapshot=snapshot, dispatcher=dispatcher)
        server.start()
    except RuntimeUnavailableError as exc:
        return CommandResult(ok=False, message=str(exc))
    except (OSError, RuntimeError, ValueError) as exc:
        if server is not None:
            with contextlib.suppress(Exception):
                server.stop()
        if dispatcher is not None:
            with contextlib.suppress(Exception):
                dispatcher.stop()
        if identity_session is not None:
            identity_session.clear()
        if lifecycle_binding is not None:
            lifecycle_binding.detach()
        elif coordinator is not None:
            coordinator.clear()
        return CommandResult(ok=False, message=str(exc))
    except Exception:
        if server is not None:
            with contextlib.suppress(Exception):
                server.stop()
        if dispatcher is not None:
            with contextlib.suppress(Exception):
                dispatcher.stop()
        if identity_session is not None:
            identity_session.clear()
        if lifecycle_binding is not None:
            lifecycle_binding.detach()
        elif coordinator is not None:
            coordinator.clear()
        return CommandResult(ok=False, message="OpenCAD bridge could not start.")

    _set_lifecycle_binding(lifecycle_binding)
    _set_identity_session(identity_session)
    _set_coordinator(coordinator)
    _set_dispatcher(dispatcher)
    _set_server(server)
    return CommandResult(
        ok=True,
        message=f"OpenCAD bridge started on {config.host}:{server.port}.",
    )


def stop_bridge() -> CommandResult:
    global _SERVER

    server = _get_server()
    dispatcher = _get_dispatcher()
    identity_session = _get_identity_session()
    lifecycle_binding = _get_lifecycle_binding()
    coordinator = _get_coordinator()
    _set_server(None)
    _set_dispatcher(None)
    _set_identity_session(None)
    _set_lifecycle_binding(None)
    _set_coordinator(None)

    cleanup_failed = False
    for cleanup in (
        dispatcher.stop if dispatcher is not None else None,
        server.stop if server is not None else None,
        lifecycle_binding.detach if lifecycle_binding is not None else None,
        identity_session.clear if identity_session is not None else None,
        (coordinator.clear if coordinator is not None and identity_session is None else None),
    ):
        if cleanup is None:
            continue
        try:
            cleanup()
        except Exception:
            cleanup_failed = True

    if cleanup_failed:
        return CommandResult(ok=False, message="OpenCAD bridge cleanup failed.")
    if server is None:
        return CommandResult(ok=True, message="OpenCAD bridge is not running.")
    return CommandResult(ok=True, message="OpenCAD bridge stopped.")


def _print_result(result: CommandResult) -> None:
    console = getattr(FreeCAD, "Console", None)
    if console is None:
        return
    if result.ok:
        console.PrintMessage(result.message + "\n")
    else:
        console.PrintError(result.message + "\n")


class OpenCADStartBridgeCommand:
    def GetResources(self) -> dict[str, str]:  # noqa: N802 - FreeCAD API name.
        return {
            "MenuText": "Start Bridge",
            "ToolTip": "Start the authenticated local OpenCAD bridge.",
        }

    def Activated(self) -> None:  # noqa: N802 - FreeCAD API name.
        _print_result(start_bridge_from_environment())

    def IsActive(self) -> bool:  # noqa: N802 - FreeCAD API name.
        return True


class OpenCADStopBridgeCommand:
    def GetResources(self) -> dict[str, str]:  # noqa: N802 - FreeCAD API name.
        return {
            "MenuText": "Stop Bridge",
            "ToolTip": "Stop the local OpenCAD bridge.",
        }

    def Activated(self) -> None:  # noqa: N802 - FreeCAD API name.
        _print_result(stop_bridge())

    def IsActive(self) -> bool:  # noqa: N802 - FreeCAD API name.
        return True


def register_commands(freecad_gui_module: Any | None = None) -> None:
    gui = freecad_gui_module if freecad_gui_module is not None else FreeCADGui
    if gui is None:
        return
    registered = getattr(gui, _REGISTERED_ATTR, set())
    if not isinstance(registered, set):
        registered = set()
    if "OpenCAD_StartBridge" not in registered:
        gui.addCommand("OpenCAD_StartBridge", OpenCADStartBridgeCommand())
        registered.add("OpenCAD_StartBridge")
    if "OpenCAD_StopBridge" not in registered:
        gui.addCommand("OpenCAD_StopBridge", OpenCADStopBridgeCommand())
        registered.add("OpenCAD_StopBridge")
    setattr(gui, _REGISTERED_ATTR, registered)


def _get_server() -> OpenCADBridgeServer | None:
    global _SERVER
    server = getattr(builtins, _STATE_ATTR, None)
    _SERVER = server
    return server


def _set_server(server: OpenCADBridgeServer | None) -> None:
    global _SERVER
    if server is None:
        with contextlib.suppress(AttributeError):
            delattr(builtins, _STATE_ATTR)
    else:
        setattr(builtins, _STATE_ATTR, server)
    _SERVER = server


def _get_dispatcher() -> MainThreadDispatcher | None:
    dispatcher = getattr(builtins, _DISPATCHER_ATTR, None)
    return dispatcher


def _set_dispatcher(dispatcher: MainThreadDispatcher | None) -> None:
    if dispatcher is None:
        with contextlib.suppress(AttributeError):
            delattr(builtins, _DISPATCHER_ATTR)
    else:
        setattr(builtins, _DISPATCHER_ATTR, dispatcher)


def _get_identity_session() -> IdentitySession | None:
    identity_session = getattr(builtins, _IDENTITY_ATTR, None)
    return identity_session


def _set_identity_session(identity_session: IdentitySession | None) -> None:
    if identity_session is None:
        with contextlib.suppress(AttributeError):
            delattr(builtins, _IDENTITY_ATTR)
    else:
        setattr(builtins, _IDENTITY_ATTR, identity_session)


def _get_lifecycle_binding() -> FreeCADLifecycleObserverBinding | None:
    binding = getattr(builtins, _LIFECYCLE_ATTR, None)
    return binding


def _set_lifecycle_binding(binding: FreeCADLifecycleObserverBinding | None) -> None:
    if binding is None:
        with contextlib.suppress(AttributeError):
            delattr(builtins, _LIFECYCLE_ATTR)
    else:
        setattr(builtins, _LIFECYCLE_ATTR, binding)


def _get_coordinator() -> BridgeGenerationStateCoordinator | None:
    return getattr(builtins, _COORDINATOR_ATTR, None)


def _set_coordinator(
    coordinator: BridgeGenerationStateCoordinator | None,
) -> None:
    if coordinator is None:
        with contextlib.suppress(AttributeError):
            delattr(builtins, _COORDINATOR_ATTR)
    else:
        setattr(builtins, _COORDINATOR_ATTR, coordinator)


atexit.register(stop_bridge)
