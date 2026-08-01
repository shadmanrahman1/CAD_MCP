from __future__ import annotations

import hashlib
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest


def load_build_module():
    script = Path("scripts/build_freecad_addon.py").resolve()
    spec = importlib.util.spec_from_file_location("build_freecad_addon", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "backup_name",
    (
        "OpenCADBridge-backup",
        "backup-OpenCADBridge",
        "OLD_open-cad-bridge",
        "OpenCADBridgeCopy2",
    ),
)
def test_build_rejects_backup_like_addon_inside_freecad_scan_path(
    tmp_path: Path,
    backup_name: str,
) -> None:
    build_module = load_build_module()
    scan_root = tmp_path / "FreeCAD" / "Mod"
    backup = scan_root / backup_name
    backup.mkdir(parents=True)
    output = scan_root / "OpenCADBridge"

    with pytest.raises(ValueError, match="backup-like OpenCADBridge"):
        build_module.build_addon(output)

    assert not output.exists()


def test_scan_guard_preserves_output_and_ignores_unrelated_nested_assets(
    tmp_path: Path,
) -> None:
    build_module = load_build_module()
    scan_root = tmp_path / "FreeCAD" / "Mod"
    output = scan_root / "OpenCADBridge"
    output.mkdir(parents=True)
    sentinel = output / "existing.txt"
    sentinel.write_text("preserve on conflict", encoding="utf-8")
    backup = scan_root / "backup-OpenCADBridge"
    backup.mkdir()

    with pytest.raises(ValueError, match="backup-OpenCADBridge"):
        build_module.build_addon(output)

    assert sentinel.read_text(encoding="utf-8") == "preserve on conflict"

    backup.rmdir()
    unrelated = scan_root / "OtherAddon" / "assets" / "OpenCADBridgeFixture"
    unrelated.mkdir(parents=True)
    built = build_module.build_addon(output)
    assert built == output
    assert unrelated.is_dir()


def test_scan_guard_rejects_distinct_alias_with_same_resolved_target(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    build_module = load_build_module()
    scan_root = tmp_path / "FreeCAD" / "Mod"
    output = scan_root / "OpenCADBridge"
    output.mkdir(parents=True)
    sentinel = output / "existing.txt"
    sentinel.write_text("preserve on alias conflict", encoding="utf-8")
    alias = scan_root / "backup-OpenCADBridge"
    alias.mkdir()
    original_resolve = Path.resolve
    alias_entry = alias.absolute()
    intended_entry = output.absolute()

    def resolve_same_target(path: Path, strict: bool = False) -> Path:
        if path.absolute() == alias_entry:
            return intended_entry
        return original_resolve(path, strict=strict)

    monkeypatch.setattr(Path, "resolve", resolve_same_target)
    assert alias.resolve() == output.absolute()

    with pytest.raises(ValueError, match="backup-OpenCADBridge"):
        build_module.build_addon(output)

    assert sentinel.read_text(encoding="utf-8") == "preserve on alias conflict"


def test_scan_guard_rejects_nested_duplicate_addon_layout(tmp_path: Path) -> None:
    build_module = load_build_module()
    output = tmp_path / "FreeCAD" / "Mod" / "OpenCADBridge"
    nested = output / "OpenCADBridge"
    nested.mkdir(parents=True)

    with pytest.raises(ValueError, match=r"OpenCADBridge.*OpenCADBridge"):
        build_module.build_addon(output)

    assert nested.is_dir()


def test_staged_addon_imports_without_repo_pythonpath(tmp_path) -> None:
    build_module = load_build_module()
    addon_dir = build_module.build_addon(tmp_path / "OpenCADBridge")

    assert (addon_dir / "bridge_server.py").exists()
    assert (addon_dir / "commands.py").exists()
    assert (addon_dir / "dependency_cleanup.py").exists()
    assert (addon_dir / "dependency_graph_adapter.py").exists()
    assert (addon_dir / "document_lifecycle.py").exists()
    assert (addon_dir / "gui_dispatcher.py").exists()
    assert (addon_dir / "generation_state.py").exists()
    assert (addon_dir / "identity_session.py").exists()
    assert (addon_dir / "object_listing_adapter.py").exists()
    assert (addon_dir / "readonly_adapter.py").exists()
    assert (addon_dir / "response_encoding.py").exists()
    assert (addon_dir / "opencad_protocol" / "document.py").exists()
    assert (addon_dir / "opencad_protocol" / "dependency_inspection.py").exists()
    assert (addon_dir / "opencad_protocol" / "object_listing.py").exists()
    assert (addon_dir / "opencad_protocol").is_dir()
    assert not (addon_dir / "opencad_freecad_adapter").exists()
    assert not any(
        path.name == "__pycache__" or path.suffix in {".pyc", ".pyo"}
        for path in addon_dir.rglob("*")
    )

    code = """
import sys
assert all('packages' not in path for path in sys.path)
import OpenCADBridge.bridge_server as bridge_server
import OpenCADBridge.commands
import OpenCADBridge.dependency_cleanup
import OpenCADBridge.dependency_graph_adapter
import OpenCADBridge.document_lifecycle
import OpenCADBridge.generation_state
import OpenCADBridge.identity_session
import OpenCADBridge.object_listing_adapter
import OpenCADBridge.readonly_adapter
import OpenCADBridge.response_encoding
import opencad_protocol.dependency_inspection as dependency_protocol
import opencad_protocol.document as document_protocol
import opencad_protocol.object_listing as object_listing_protocol
assert bridge_server.DEFAULT_BRIDGE_HOST == '127.0.0.1'
assert dependency_protocol.DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD == 'document.get_dependency_graph'
assert document_protocol.DOCUMENT_GET_ACTIVE_METHOD == 'document.get_active'
assert object_listing_protocol.DOCUMENT_LIST_OBJECTS_METHOD == 'document.list_objects'
assert 'opencad_freecad_adapter' not in sys.modules
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(tmp_path)
    result = subprocess.run(
        [sys.executable, "-S", "-c", code],
        cwd=tmp_path,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr


def test_staged_addon_package_import_registers_commands_without_repo_paths(tmp_path) -> None:
    build_module = load_build_module()
    addon_dir = build_module.build_addon(tmp_path / "OpenCADBridge")
    stale = addon_dir / "stale.py"
    stale.write_text("raise RuntimeError('stale file survived')\n", encoding="utf-8")
    addon_dir = build_module.build_addon(tmp_path / "OpenCADBridge")
    assert not stale.exists()

    runner_dir = tmp_path / "runner"
    runner_dir.mkdir()
    code = """
import sys
import types

for name in list(sys.modules):
    if name.startswith(("OpenCADBridge", "opencad_protocol", "opencad_freecad_adapter")):
        del sys.modules[name]

repo_markers = ("apps/freecad_addon", "packages/protocol", "packages/freecad_adapter")
normalized_paths = [path.replace("\\\\", "/") for path in sys.path]
assert not any(marker in path for marker in repo_markers for path in normalized_paths)

freecad = types.ModuleType("FreeCAD")
freecad.Console = types.SimpleNamespace(
    PrintMessage=lambda _message: None,
    PrintError=lambda _message: None,
)

class FakeGuiModule(types.ModuleType):
    def __init__(self) -> None:
        super().__init__("FreeCADGui")
        self.commands = {}
        self.command_calls = []
        self.workbenches = []

    def addCommand(self, name, command):
        self.command_calls.append(name)
        self.commands[name] = command

    def addWorkbench(self, workbench):
        self.workbenches.append(workbench)

    def listCommands(self):
        return list(self.commands)

freecad_gui = FakeGuiModule()

sys.modules["FreeCAD"] = freecad
sys.modules["FreeCADGui"] = freecad_gui

import OpenCADBridge.Init
import OpenCADBridge.InitGui

assert freecad_gui.workbenches
freecad_gui.workbenches[0].Initialize()
freecad_gui.workbenches[0].Initialize()
assert "OpenCAD_StartBridge" in freecad_gui.listCommands()
assert "OpenCAD_StopBridge" in freecad_gui.listCommands()
assert freecad_gui.command_calls == ["OpenCAD_StartBridge", "OpenCAD_StopBridge"]
assert "opencad_freecad_adapter" not in sys.modules
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(tmp_path)
    result = subprocess.run(
        [sys.executable, "-S", "-c", code],
        cwd=runner_dir,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr


def test_staged_initgui_entry_file_mode_registers_commands_without_repo_paths(tmp_path) -> None:
    build_module = load_build_module()
    addon_dir = build_module.build_addon(tmp_path / "OpenCADBridge")

    runner_dir = tmp_path / "runner"
    runner_dir.mkdir()
    code = """
import sys
import types
from pathlib import Path

addon_dir = Path(sys.argv[1])
for name in list(sys.modules):
    if name.startswith(("OpenCADBridge", "opencad_protocol", "opencad_freecad_adapter")):
        del sys.modules[name]

repo_markers = ("apps/freecad_addon", "packages/protocol", "packages/freecad_adapter")
normalized_paths = [path.replace("\\\\", "/") for path in sys.path]
assert not any(marker in path for marker in repo_markers for path in normalized_paths)
sys.path.insert(0, str(addon_dir))

freecad = types.ModuleType("FreeCAD")
freecad.Console = types.SimpleNamespace(
    PrintMessage=lambda _message: None,
    PrintError=lambda _message: None,
)

class FakeGuiModule(types.ModuleType):
    def __init__(self) -> None:
        super().__init__("FreeCADGui")
        self.commands = {}
        self.command_calls = []
        self.workbenches = []

    def addCommand(self, name, command):
        self.command_calls.append(name)
        self.commands[name] = command

    def addWorkbench(self, workbench):
        self.workbenches.append(workbench)

    def listCommands(self):
        return list(self.commands)

class Workbench:
    def __init__(self) -> None:
        self.menus = []
        self.toolbars = []

    def appendMenu(self, name, commands):
        self.menus.append((name, list(commands)))

    def appendToolbar(self, name, commands):
        self.toolbars.append((name, list(commands)))

freecad_gui = FakeGuiModule()
sys.modules["FreeCAD"] = freecad
sys.modules["FreeCADGui"] = freecad_gui

globals_for_loader = {
    "__builtins__": __builtins__,
    "__name__": "__freecad_loader_InitGui__",
    "Workbench": Workbench,
}
assert "__file__" not in globals_for_loader
source = (addon_dir / "InitGui.py").read_text(encoding="utf-8")
exec(compile(source, "OpenCADBridge/InitGui.py", "exec"), globals_for_loader)

assert freecad_gui.workbenches
workbench = freecad_gui.workbenches[0]
for key in list(globals_for_loader):
    if key != "__builtins__":
        del globals_for_loader[key]
workbench.Initialize()
workbench.Initialize()
assert "OpenCAD_StartBridge" in freecad_gui.listCommands()
assert "OpenCAD_StopBridge" in freecad_gui.listCommands()
assert freecad_gui.command_calls == ["OpenCAD_StartBridge", "OpenCAD_StopBridge"]
assert workbench.menus == [("OpenCAD", ["OpenCAD_StartBridge", "OpenCAD_StopBridge"])]
assert workbench.toolbars == [("OpenCAD", ["OpenCAD_StartBridge", "OpenCAD_StopBridge"])]
assert "opencad_freecad_adapter" not in sys.modules
assert "commands" in sys.modules
assert "document_lifecycle" in sys.modules
assert "generation_state" in sys.modules
assert "identity_session" in sys.modules
assert "object_listing_adapter" in sys.modules
assert "readonly_adapter" in sys.modules
assert "response_encoding" in sys.modules
assert "opencad_protocol.document" in sys.modules
assert "opencad_protocol.object_listing" in sys.modules
"""
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    result = subprocess.run(
        [sys.executable, "-S", "-c", code, str(addon_dir)],
        cwd=runner_dir,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr


def test_staged_critical_files_have_exact_source_sha256_parity(tmp_path) -> None:
    build_module = load_build_module()
    addon_dir = build_module.build_addon(tmp_path / "OpenCADBridge")
    source_dir = Path("apps/freecad_addon/OpenCADBridge")
    critical_files = (
        "bridge_server.py",
        "commands.py",
        "dependency_cleanup.py",
        "dependency_graph_adapter.py",
        "document_lifecycle.py",
        "generation_state.py",
        "gui_dispatcher.py",
        "identity_session.py",
        "object_listing_adapter.py",
        "readonly_adapter.py",
        "response_encoding.py",
    )

    for filename in critical_files:
        source_hash = hashlib.sha256((source_dir / filename).read_bytes()).hexdigest()
        staged_hash = hashlib.sha256((addon_dir / filename).read_bytes()).hexdigest()
        assert staged_hash == source_hash

    protocol_source = Path("packages/protocol/opencad_protocol/object_listing.py")
    protocol_staged = addon_dir / "opencad_protocol" / "object_listing.py"
    assert (
        hashlib.sha256(protocol_staged.read_bytes()).hexdigest()
        == hashlib.sha256(protocol_source.read_bytes()).hexdigest()
    )
    dependency_protocol_source = Path("packages/protocol/opencad_protocol/dependency_inspection.py")
    dependency_protocol_staged = addon_dir / "opencad_protocol" / "dependency_inspection.py"
    assert (
        hashlib.sha256(dependency_protocol_staged.read_bytes()).hexdigest()
        == hashlib.sha256(dependency_protocol_source.read_bytes()).hexdigest()
    )
