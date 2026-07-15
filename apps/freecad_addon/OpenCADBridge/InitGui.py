"""FreeCAD GUI init placeholder for OpenCADBridge."""

from typing import Any

try:
    _BaseWorkbench: Any = Workbench  # type: ignore[name-defined]
except NameError:  # Tests and non-FreeCAD imports.
    _BaseWorkbench = object


class OpenCADBridgeWorkbench(_BaseWorkbench):
    MenuText = "OpenCAD Bridge"
    ToolTip = "Authenticated local OpenCAD Forge bridge."
    Icon = ""

    def Initialize(self) -> None:  # noqa: N802 - FreeCAD API name.
        if getattr(self, "_opencad_initialized", False):
            return None
        try:
            from importlib import import_module

            import FreeCADGui as freecad_gui  # type: ignore
        except ImportError:  # pragma: no cover - only available inside FreeCAD.
            self._opencad_initialized = True
            return None

        try:
            commands_module = import_module("OpenCADBridge.commands")
        except ModuleNotFoundError as exc:
            if exc.name != "OpenCADBridge":
                raise
            commands_module = import_module("commands")

        command_names = ["OpenCAD_StartBridge", "OpenCAD_StopBridge"]
        commands_module.register_commands(freecad_gui)
        if hasattr(self, "appendMenu"):
            self.appendMenu("OpenCAD", command_names)
        if hasattr(self, "appendToolbar"):
            self.appendToolbar("OpenCAD", command_names)
        self._opencad_initialized = True
        return None

    def Activated(self) -> None:  # noqa: N802 - FreeCAD API name.
        return None

    def Deactivated(self) -> None:  # noqa: N802 - FreeCAD API name.
        return None


try:
    import FreeCADGui as _freecad_gui  # type: ignore
except ImportError:  # pragma: no cover - only available inside FreeCAD.
    _freecad_gui = None  # type: ignore

if _freecad_gui is not None:  # pragma: no cover - only available inside FreeCAD.
    _freecad_gui.addWorkbench(OpenCADBridgeWorkbench())
