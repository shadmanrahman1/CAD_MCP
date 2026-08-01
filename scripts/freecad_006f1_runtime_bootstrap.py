"""FreeCAD GUI-thread bootstrap for the autonomous 006F.1 runtime smoke."""

from __future__ import annotations

import json
import os
from pathlib import Path

import FreeCAD  # type: ignore
from OpenCADBridge import commands
from PySide import QtCore  # type: ignore


def _runtime_root() -> Path:
    value = os.environ.get("CADFORGE_006F1_RUNTIME_ROOT", "")
    if not value or len(value) > 1024:
        raise RuntimeError("runtime root is unavailable")
    root = Path(value).absolute()
    if not root.is_dir() or not root.name.startswith("cadforge-006f1-"):
        raise RuntimeError("runtime root is invalid")
    return root


def _write_state(root: Path, name: str, payload: dict[str, object]) -> None:
    target = root / name
    temporary = target.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    temporary.replace(target)


def _quit_application() -> None:
    application = QtCore.QCoreApplication.instance()
    if application is not None:
        application.quit()


def _bootstrap() -> None:
    root = _runtime_root()
    before_active = FreeCAD.activeDocument() is not None
    result = commands.start_bridge_from_environment()
    server = commands._get_server()
    if not result.ok or server is None:
        _write_state(
            root,
            "startup-state.json",
            {
                "schema": "cadforge.006f1-freecad-startup/0.1",
                "passed": False,
                "active_document_before": before_active,
                "error": "bridge_start_failed",
            },
        )
        QtCore.QTimer.singleShot(0, _quit_application)
        return

    _write_state(
        root,
        "startup-state.json",
        {
            "schema": "cadforge.006f1-freecad-startup/0.1",
            "passed": True,
            "active_document_before": before_active,
            "active_document_after_start": FreeCAD.activeDocument() is not None,
            "host": "127.0.0.1",
            "port": server.port,
            "bridge_version": "0.1.0",
            "protocol_version": "0.1",
            "token_persisted": False,
        },
    )

    timer = QtCore.QTimer()
    timer.setInterval(100)

    def stop_when_requested() -> None:
        if not (root / "stop.request").is_file():
            return
        timer.stop()
        stopped = commands.stop_bridge()
        _write_state(
            root,
            "stopped-state.json",
            {
                "schema": "cadforge.006f1-freecad-stopped/0.1",
                "passed": stopped.ok,
                "active_document_after_stop": FreeCAD.activeDocument() is not None,
                "token_persisted": False,
            },
        )
        QtCore.QTimer.singleShot(0, _quit_application)

    timer.timeout.connect(stop_when_requested)
    timer.start()
    application = QtCore.QCoreApplication.instance()
    if application is None:
        raise RuntimeError("FreeCAD Qt application is unavailable")
    application._cadforge_006f1_timer = timer  # type: ignore[attr-defined]


try:
    _bootstrap()
except Exception:
    try:
        _write_state(
            _runtime_root(),
            "startup-state.json",
            {
                "schema": "cadforge.006f1-freecad-startup/0.1",
                "passed": False,
                "error": "bootstrap_failed",
            },
        )
    finally:
        QtCore.QTimer.singleShot(0, _quit_application)
