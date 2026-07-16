from __future__ import annotations

import sys
import time

import pytest
from opencad_freecad_adapter import BridgeClient, BridgeSettings
from OpenCADBridge import InitGui, commands
from OpenCADBridge.gui_dispatcher import (
    DispatcherRuntime,
    DispatcherRuntimeMetadata,
    MainThreadDispatcher,
)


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

    @staticmethod
    def Version() -> tuple[str, str, str]:
        return ("1", "0", "2")


class FakePart:
    OCC_VERSION = "7.8.1"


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


def make_started_dispatcher() -> MainThreadDispatcher:
    runtime = CommandRuntime()
    dispatcher = MainThreadDispatcher()
    dispatcher.attach_runtime(runtime.runtime())
    dispatcher.start()
    return dispatcher


def teardown_function() -> None:
    commands.stop_bridge()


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


def test_command_stop_start_uses_fresh_dispatcher_generation(monkeypatch) -> None:
    monkeypatch.setenv("OPENCAD_BRIDGE_TOKEN", "command-token")
    monkeypatch.setenv("OPENCAD_BRIDGE_PORT", "0")
    created: list[MainThreadDispatcher] = []

    def factory() -> MainThreadDispatcher:
        dispatcher = make_started_dispatcher()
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
