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
    from .gui_dispatcher import MainThreadDispatcher, create_qt_dispatcher
except ImportError:  # Staged FreeCAD add-on imports modules from its root directory.
    from bridge_server import (  # type: ignore
        DEFAULT_BRIDGE_HOST,
        DEFAULT_BRIDGE_PORT,
        BridgeServerConfig,
        OpenCADBridgeServer,
    )
    from gui_dispatcher import MainThreadDispatcher, create_qt_dispatcher  # type: ignore

from opencad_protocol.handshake import BridgeHandshakeResult
from opencad_protocol.validation import ProtocolValidationError
from opencad_protocol.version import BRIDGE_VERSION, PROTOCOL_VERSION

_SERVER: OpenCADBridgeServer | None = None
_STATE_ATTR = "_opencad_bridge_server"
_DISPATCHER_ATTR = "_opencad_bridge_dispatcher"
_REGISTERED_ATTR = "_opencad_bridge_registered_commands"


@dataclass(frozen=True)
class CommandResult:
    ok: bool
    message: str


class RuntimeUnavailableError(RuntimeError):
    """Raised when a real FreeCAD runtime cannot be confirmed."""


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
            capabilities=("health", "document_read"),
        )
    except ProtocolValidationError as exc:
        raise RuntimeUnavailableError(str(exc)) from exc


def start_bridge_from_environment(
    *,
    freecad_module: Any | None = None,
    part_module: Any | None = None,
    dispatcher_factory: Callable[[], MainThreadDispatcher] | None = None,
) -> CommandResult:
    global _SERVER

    if _get_server() is not None:
        return CommandResult(ok=True, message="OpenCAD bridge is already running.")

    token = os.environ.get("OPENCAD_BRIDGE_TOKEN", "").strip()
    if not token:
        return CommandResult(ok=False, message="OPENCAD_BRIDGE_TOKEN is required.")

    host = os.environ.get("OPENCAD_BRIDGE_HOST", DEFAULT_BRIDGE_HOST)
    server: OpenCADBridgeServer | None = None
    dispatcher: MainThreadDispatcher | None = None
    try:
        port = int(os.environ.get("OPENCAD_BRIDGE_PORT", str(DEFAULT_BRIDGE_PORT)))
        config = BridgeServerConfig(host=host, port=port, session_token=token)
        snapshot = collect_runtime_snapshot(
            session_id=config.session_id,
            freecad_module=freecad_module,
            part_module=part_module,
        )
        if dispatcher_factory is not None:
            dispatcher = dispatcher_factory()
        elif FreeCADGui is not None:
            dispatcher = create_qt_dispatcher()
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
        return CommandResult(ok=False, message=str(exc))
    except Exception:
        if server is not None:
            with contextlib.suppress(Exception):
                server.stop()
        if dispatcher is not None:
            with contextlib.suppress(Exception):
                dispatcher.stop()
        return CommandResult(ok=False, message="OpenCAD bridge could not start.")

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
    if server is None:
        if dispatcher is not None:
            _set_dispatcher(None)
            dispatcher.stop()
        return CommandResult(ok=True, message="OpenCAD bridge is not running.")

    _set_server(None)
    _set_dispatcher(None)
    if dispatcher is not None:
        dispatcher.stop()
    server.stop()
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


atexit.register(stop_bridge)
