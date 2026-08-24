"""Owned lifecycle for one local build123d-mcp sidecar process (stdio only).

CADForge owns the OS process handle, deadlines, liveness, and Windows
whole-process-tree termination. The transport is a minimal newline-delimited
JSON-RPC 2.0 client sufficient for the MCP initialize handshake and
tools/call requests; server-initiated requests receive a best-effort method-
not-found reply so the peer can never block on us.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from opencad_generation.errors import (
    GenerationError,
    GenerationErrorCode,
)

_MCP_PROTOCOL_VERSION = "2024-11-05"
_CLIENT_INFO = {"name": "cadforge-generation", "version": "0.1.0"}

_FORBIDDEN_ARGUMENT_PREFIXES = (
    "--transport",
    "--http",
    "--no-sandbox",
    "--viewer-socket",
)


@dataclass(frozen=True)
class SidecarConfig:
    executable: Path
    working_directory: Path
    extra_arguments: tuple[str, ...] = ()
    startup_timeout_s: float = 60.0
    warmup_timeout_s: float = 120.0
    request_timeout_s: float = 300.0
    shutdown_timeout_s: float = 15.0

    def __post_init__(self) -> None:
        for raw_argument in self.extra_arguments:
            argument = raw_argument.lower()
            token = argument.split("=", 1)[0]
            if any(
                token == prefix or token.startswith(prefix)
                for prefix in _FORBIDDEN_ARGUMENT_PREFIXES
            ):
                raise GenerationError(
                    GenerationErrorCode.SIDECAR_HTTP_REJECTED,
                    "sidecar HTTP/unsafe transports are prohibited; local stdio only",
                )


TransportProcess = Any


@dataclass
class _Pending:
    event: threading.Event
    response: dict[str, Any] | None = None
    error: dict[str, Any] | None = None


class _StdioTransport:
    """Real process transport; injectable fake replaces this class in tests."""

    def __init__(self, config: SidecarConfig) -> None:
        self._config = config
        self.process: subprocess.Popen[bytes] | None = None

    def spawn(self) -> subprocess.Popen[bytes]:
        self.process = subprocess.Popen(  # noqa: S603 - pinned executable, no shell
            [str(self._config.executable), *self._config.extra_arguments],
            cwd=str(self._config.working_directory),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        return self.process

    def kill_tree(self, pid: int) -> bool:
        if os.name != "nt":
            return (
                subprocess.run(  # noqa: S603
                    ["kill", "-9", str(pid)], check=False
                ).returncode
                == 0
            )
        completed = subprocess.run(  # noqa: S603
            ["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True, check=False
        )
        return completed.returncode == 0


class SidecarProcessController:
    """Owns exactly one sidecar process and its bounded request corridor."""

    def __init__(
        self,
        config: SidecarConfig,
        *,
        transport_factory: Callable[[SidecarConfig], Any] | None = None,
    ) -> None:
        self._config = config
        self._transport_factory = transport_factory or _StdioTransport
        self._transport: Any | None = None
        self._process: TransportProcess | None = None
        self._pending: dict[str, _Pending] = {}
        self._pending_lock = threading.Lock()
        self._write_lock = threading.Lock()
        self._reader: threading.Thread | None = None
        self._closed = False
        self._start_lock = threading.Lock()

    @property
    def alive(self) -> bool:
        process = self._process
        return process is not None and process.poll() is None

    def start(self) -> None:
        with self._start_lock:
            if self._process is not None:
                raise GenerationError(
                    GenerationErrorCode.BACKEND_UNAVAILABLE, "sidecar already started"
                )
            if self._config.working_directory.exists() is False:
                raise GenerationError(
                    GenerationErrorCode.SIDECAR_LAUNCH_FAILED,
                    "sidecar working directory does not exist",
                )
            transport = self._transport_factory(self._config)
            process = transport.spawn()
            self._transport = transport
            self._process = process
            self._reader = threading.Thread(
                target=self._read_loop, name="cadforge-sidecar-reader", daemon=True
            )
            self._reader.start()
            try:
                self.call(
                    "initialize",
                    {
                        "protocolVersion": _MCP_PROTOCOL_VERSION,
                        "capabilities": {},
                        "clientInfo": _CLIENT_INFO,
                    },
                    timeout_s=self._config.startup_timeout_s,
                )
            except BaseException:
                self.close()
                raise
            self.notify("notifications/initialized", {})

    def warmup(self, source: str, *, timeout_s: float | None = None) -> None:
        self.call_tool(
            "execute",
            {"code": source},
            timeout_s=timeout_s if timeout_s is not None else self._config.warmup_timeout_s,
        )

    def call(self, method: str, params: dict[str, Any], *, timeout_s: float) -> dict[str, Any]:
        request_id = uuid.uuid4().hex[:16]
        message = {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}
        pending = _Pending(event=threading.Event())
        with self._pending_lock:
            self._pending[request_id] = pending
        try:
            self._send(message)
            if not pending.event.wait(timeout_s):
                self.kill_tree()
                code = (
                    GenerationErrorCode.SIDECAR_STARTUP_TIMEOUT
                    if method == "initialize"
                    else GenerationErrorCode.SIDECAR_TIMEOUT
                )
                raise GenerationError(
                    code,
                    f"sidecar did not answer {method} within {timeout_s:g}s;"
                    " process tree terminated",
                )
        finally:
            with self._pending_lock:
                self._pending.pop(request_id, None)
        if pending.error is not None:
            raw_code = str(pending.error.get("code"))
            try:
                mapped = GenerationErrorCode(raw_code)
            except ValueError:
                mapped = GenerationErrorCode.BACKEND_UNAVAILABLE
            raise GenerationError(
                mapped,
                f"sidecar rejected {method}: {str(pending.error.get('message', ''))[:200]}",
            )
        if pending.response is None:
            raise GenerationError(GenerationErrorCode.SIDECAR_DIED, "sidecar died before answering")
        return pending.response

    def notify(self, method: str, params: dict[str, Any]) -> None:
        self._send({"jsonrpc": "2.0", "method": method, "params": params})

    def call_tool(self, name: str, arguments: dict[str, Any], *, timeout_s: float) -> str:
        result = self.call(
            "tools/call", {"name": name, "arguments": arguments}, timeout_s=timeout_s
        )
        if not isinstance(result, dict):
            raise GenerationError(
                GenerationErrorCode.BACKEND_UNAVAILABLE,
                "sidecar tool result shape is invalid",
            )
        text = _extract_text(result)
        if result.get("isError") is True:
            raise GenerationError(
                GenerationErrorCode.SOURCE_EXECUTION_FAILED, _sanitize(text)[:400]
            )
        return text

    def kill_tree(self) -> None:
        process = self._process
        if process is None or process.poll() is not None:
            return
        transport = self._transport
        killed = False
        if transport is not None:
            try:
                killed = bool(transport.kill_tree(process.pid))
            except OSError:
                killed = False
        if not killed:
            try:
                process.kill()
            except OSError:
                pass
        try:
            process.wait(timeout=self._config.shutdown_timeout_s)
        except subprocess.TimeoutExpired:
            pass

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        process = self._process
        if process is not None and process.poll() is None:
            self._close_stdin()
            try:
                process.wait(timeout=self._config.shutdown_timeout_s)
            except subprocess.TimeoutExpired:
                self.kill_tree()
        self.kill_tree()
        reader = self._reader
        if reader is not None:
            reader.join(timeout=self._config.shutdown_timeout_s)
        self._fail_pending(GenerationErrorCode.SIDECAR_DIED, "sidecar closed")

    def _close_stdin(self) -> None:
        stdin = getattr(self._process, "stdin", None)
        if stdin is not None:
            try:
                stdin.close()
            except OSError:
                pass

    def _fail_pending(self, code: GenerationErrorCode, message: str) -> None:
        with self._pending_lock:
            pending_items = list(self._pending.values())
            self._pending.clear()
        for pending in pending_items:
            pending.error = {"code": code.value, "message": message}
            pending.event.set()

    def _send(self, message: dict[str, Any]) -> None:
        process = self._process
        stdin = getattr(process, "stdin", None) if process else None
        if process is None or process.poll() is not None or stdin is None:
            raise GenerationError(GenerationErrorCode.SIDECAR_DIED, "sidecar is not running")
        line = json.dumps(message, ensure_ascii=True, separators=(",", ":")) + "\n"
        with self._write_lock:
            try:
                stdin.write(line.encode("ascii"))
                stdin.flush()
            except OSError as exc:
                raise GenerationError(
                    GenerationErrorCode.SIDECAR_DIED, "sidecar pipe closed"
                ) from exc

    def _read_loop(self) -> None:
        process = self._process
        stdout = getattr(process, "stdout", None)
        if process is None or stdout is None:
            return
        while True:
            try:
                raw = stdout.readline()
            except OSError:
                break
            if not raw:
                break
            message = _parse_line(raw)
            if message is None:
                continue
            self._dispatch(message)

    def _dispatch(self, message: dict[str, Any]) -> None:
        if "method" in message:
            request_id = message.get("id")
            if isinstance(request_id, str | int):
                try:
                    self._send(
                        {
                            "jsonrpc": "2.0",
                            "id": request_id,
                            "error": {"code": -32601, "message": "method not found"},
                        }
                    )
                except GenerationError:
                    pass
            return
        request_id = message.get("id")
        if not isinstance(request_id, str):
            return
        with self._pending_lock:
            pending = self._pending.get(request_id)
        if pending is None:
            return
        if "error" in message and message["error"] is not None:
            pending.error = message["error"]
        else:
            pending.response = message.get("result")
        pending.event.set()


def _parse_line(raw: bytes) -> dict[str, Any] | None:
    try:
        parsed = json.loads(raw.decode("utf-8", errors="replace"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    return parsed if isinstance(parsed, dict) else None


_HOST_PATH = re.compile(r"[A-Za-z]:[\\/][^\s\"']+")


def _sanitize(text: str) -> str:
    return _HOST_PATH.sub("<path>", text)


def _extract_text(result: dict[str, Any]) -> str:
    content = result.get("content")
    fragments: list[str] = []
    if isinstance(content, list):
        for item in content:
            if isinstance(item, dict) and isinstance(item.get("text"), str):
                fragments.append(item["text"])
    structured = result.get("structuredContent")
    if isinstance(structured, dict):
        fragments.append(json.dumps(structured, ensure_ascii=True))
    return "\n".join(fragments)
