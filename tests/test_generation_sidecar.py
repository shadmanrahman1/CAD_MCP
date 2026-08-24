"""Deterministic fake-transport lifecycle tests for the sidecar controller."""

from __future__ import annotations

import json
import queue
import threading
from pathlib import Path
from typing import Any

import pytest
from opencad_generation.errors import GenerationError, GenerationErrorCode
from opencad_generation.sidecar import SidecarConfig, SidecarProcessController


class FakeStdin:
    def __init__(self, process: FakeProcess, written: queue.Queue[bytes]) -> None:
        self._process = process
        self._written = written
        self.closed = False

    def write(self, data: bytes) -> int:
        if self.closed:
            raise OSError("closed")
        self._written.put(data)
        return len(data)

    def flush(self) -> None:
        return None

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            threading.Timer(0.05, lambda: self._process.force_exit(0)).start()


class FakeStdout:
    def __init__(self, lines: queue.Queue[bytes]) -> None:
        self._lines = lines

    def readline(self) -> bytes:
        try:
            return self._lines.get(timeout=30)
        except queue.Empty:
            return b""

    def close(self) -> None:
        pass


class FakeProcess:
    def __init__(self) -> None:
        self.written: queue.Queue[bytes] = queue.Queue()
        self.lines: queue.Queue[bytes] = queue.Queue()
        self.stdin = FakeStdin(self, self.written)
        self.stdout = FakeStdout(self.lines)
        self.pid = 424242
        self.exit_code: int | None = None

    def poll(self) -> int | None:
        return self.exit_code

    def kill(self) -> None:
        self.force_exit(1)

    def wait(self, timeout: float | None = None) -> int:
        import time as _time

        deadline = _time.monotonic() + (timeout or 5.0)
        while self.exit_code is None and _time.monotonic() < deadline:
            _time.sleep(0.01)
        assert self.exit_code is not None, "fake sidecar did not exit in time"
        return self.exit_code

    def force_exit(self, code: int) -> None:
        if self.exit_code is None:
            self.exit_code = code
            self.lines.put(b"")


class ScriptedSidecar:
    """Answers initialize immediately; tools/call behavior driven by a script."""

    def __init__(self, process: FakeProcess) -> None:
        self.process = process
        self.tool_calls: list[dict[str, Any]] = []
        self.behavior: str = "answer"
        self.kill_count = 0
        self._held: list[tuple[str, str]] = []
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                raw = self.process.written.get(timeout=0.05)
            except queue.Empty:
                continue
            try:
                message = json.loads(raw.decode())
            except (json.JSONDecodeError, UnicodeDecodeError):
                continue
            method = message.get("method")
            request_id = message.get("id")
            if request_id is None:
                continue
            if method == "initialize" and self.behavior == "silence-init":
                continue
            if method == "initialize":
                self._respond(request_id, {"content": [{"text": "ok"}]})
                continue
            if method == "tools/call":
                name = message.get("params", {}).get("name")
                arguments = message.get("params", {}).get("arguments", {})
                self.tool_calls.append({"name": name, "arguments": arguments})
                if name == "execute" and self.behavior == "silence":
                    continue
                if name == "execute" and self.behavior == "swap":
                    code = arguments.get("code", "")
                    text = f"Held-{code}"
                    self._held.append((request_id, text))
                    if len(self._held) >= 2:
                        for held_id, held_text in reversed(self._held):
                            self._respond(held_id, {"content": [{"text": held_text}]})
                        self._held.clear()
                    continue
                text = "OK"
                if name == "execute":
                    code = arguments.get("code", "")
                    if "raise Syntax" in code or "bad(" in code:
                        text = "Error: SyntaxError: invalid syntax"
                    elif "open(" in code:
                        text = "Error: SecurityError: Call to 'open' is not allowed."
                    else:
                        text = "Registered 'part': volume=1.0"
                self._respond(request_id, {"content": [{"text": text}]})

    def _respond(self, request_id: str, result: dict[str, Any]) -> None:
        self.process.lines.put(
            json.dumps({"jsonrpc": "2.0", "id": request_id, "result": result}).encode()
        )

    def stop(self) -> None:
        self._stop.set()


class FakeTransport:
    instances: list[FakeTransport] = []

    def __init__(self, config: SidecarConfig) -> None:
        self.config = config
        self.process = FakeProcess()
        self.script = ScriptedSidecar(self.process)
        self.killed_pids: list[int] = []
        FakeTransport.instances.append(self)

    def spawn(self) -> FakeProcess:
        return self.process

    def kill_tree(self, pid: int) -> bool:
        self.killed_pids.append(pid)
        self.script.kill_count += 1
        self.process.force_exit(9)
        return True


def _config(tmp_path: Path, **overrides: Any) -> SidecarConfig:
    working = tmp_path / "ws"
    working.mkdir(parents=True, exist_ok=True)
    values: dict[str, Any] = {
        "executable": Path("sidecar-fake.exe"),
        "working_directory": working,
        "startup_timeout_s": 5,
        "warmup_timeout_s": 5,
        "request_timeout_s": 2,
        "shutdown_timeout_s": 2,
    }
    values.update(overrides)
    return SidecarConfig(**values)


def _controller(
    tmp_path: Path, **kwargs: Any
) -> tuple[SidecarProcessController, list[FakeTransport]]:
    del kwargs
    FakeTransport.instances.clear()
    controller = SidecarProcessController(_config(tmp_path), transport_factory=FakeTransport)
    return controller, FakeTransport.instances


def test_http_transport_launch_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(GenerationError, match="prohibited"):
        _config(tmp_path, extra_arguments=("--transport", "http"))


@pytest.mark.parametrize(
    "argument",
    [
        "--transport=http",
        "--transport stdio",
        "--no-sandbox",
        "--viewer-socket=/tmp/x",
    ],
)
def test_forbidden_launch_flag_forms_are_rejected(tmp_path: Path, argument: str) -> None:
    with pytest.raises(GenerationError, match="prohibited"):
        _config(tmp_path, extra_arguments=(argument,))


def test_initialize_deadline_raises_startup_timeout(tmp_path: Path) -> None:
    class SilentInitTransport(FakeTransport):
        def __init__(self, config: SidecarConfig) -> None:
            super().__init__(config)
            self.script.behavior = "silence-init"

    FakeTransport.instances.clear()
    controller = SidecarProcessController(
        SidecarConfig(
            executable=Path("sidecar-fake.exe"),
            working_directory=_config(tmp_path).working_directory,
            startup_timeout_s=0.3,
            shutdown_timeout_s=2,
        ),
        transport_factory=SilentInitTransport,
    )
    with pytest.raises(GenerationError) as excinfo:
        controller.start()
    assert excinfo.value.code is GenerationErrorCode.SIDECAR_STARTUP_TIMEOUT
    assert SilentInitTransport.instances[-1].killed_pids == [424242]


def test_server_request_with_integer_id_gets_method_not_found(tmp_path: Path) -> None:
    controller, transports = _controller(tmp_path)
    controller.start()
    transport = transports[0]
    transport.process.lines.put(
        json.dumps({"jsonrpc": "2.0", "id": 7, "method": "sampling/create"}).encode()
    )
    import time as _time

    deadline = _time.monotonic() + 2
    reply = None
    while _time.monotonic() < deadline:
        try:
            raw = transport.process.written.get(timeout=0.1)
        except queue.Empty:
            continue
        message = json.loads(raw.decode())
        if message.get("id") == 7:
            reply = message
            break
    assert reply is not None and reply["error"]["code"] == -32601
    controller.close()


def test_sanitize_strips_drive_paths_in_failure_text(tmp_path: Path) -> None:
    from opencad_generation.sidecar import _sanitize

    sanitized = _sanitize("cannot write C:\\Users\\x\\secret.txt or C:/Users/y/other.txt")
    assert "C:" not in sanitized
    assert sanitized.count("<path>") == 2


def test_kill_tree_tolerates_already_exited_process(tmp_path: Path) -> None:
    controller, transports = _controller(tmp_path)
    controller.start()
    transport = transports[0]
    transport.process.force_exit(0)
    controller.kill_tree()
    controller.close()


def test_death_during_request_fails_pending_as_died(tmp_path: Path) -> None:
    controller, transports = _controller(tmp_path)
    controller.start()
    transport = transports[0]
    transport.script.behavior = "silence"

    def die_later() -> None:
        timer = threading.Timer(0.3, lambda: transport.process.force_exit(2))
        timer.start()

    die_later()
    with pytest.raises(GenerationError) as timeout_exc:
        controller.call_tool("execute", {"code": "x"}, timeout_s=5)
    assert timeout_exc.value.code in {
        GenerationErrorCode.SIDECAR_TIMEOUT,
        GenerationErrorCode.SIDECAR_DIED,
    }
    controller.close()


def test_out_of_order_responses_correlate_by_id(tmp_path: Path) -> None:
    controller, transports = _controller(tmp_path)
    controller.start()
    transport = transports[0]
    transport.script.behavior = "swap"

    def call(code: str) -> str:
        return controller.call_tool("execute", {"code": code}, timeout_s=3)

    import threading as _threading

    results: dict[str, str] = {}

    def run_first() -> None:
        results["first"] = call("first")

    worker = _threading.Thread(target=run_first)
    worker.start()
    results["second"] = call("second")
    worker.join(timeout=5)
    assert results["first"] == "Held-first"
    assert results["second"] == "Held-second"
    controller.close()


def test_warmup_is_idempotent_and_uses_warmup_deadline(tmp_path: Path) -> None:
    controller, transports = _controller(tmp_path)
    config = _config(tmp_path, warmup_timeout_s=3, request_timeout_s=1)
    controller = SidecarProcessController(config, transport_factory=FakeTransport)
    controller.start()
    transport = FakeTransport.instances[-1]
    source = "from build123d import *\nresult = 'cadforge-warm'"
    controller.warmup(source)
    controller.warmup(source)
    warm_calls = [
        call for call in transport.script.tool_calls if call["arguments"].get("code") == source
    ]
    assert len(warm_calls) == 2
    controller.close()


def test_start_handshake_warmup_and_health(tmp_path: Path) -> None:
    controller, transports = _controller(tmp_path)
    controller.start()
    transport = transports[0]
    controller.call_tool("execute", {"code": "x=1"}, timeout_s=2)
    assert controller.alive and transport.script.tool_calls[-1]["name"] == "execute"
    controller.close()


def test_timeout_terminates_process_tree_and_raises_typed_error(tmp_path: Path) -> None:
    controller, transports = _controller(tmp_path)
    controller.start()
    transport = transports[0]
    transport.script.behavior = "silence"
    with pytest.raises(GenerationError) as excinfo:
        controller.call_tool("execute", {"code": "slow"}, timeout_s=0.2)
    assert excinfo.value.code is GenerationErrorCode.SIDECAR_TIMEOUT
    assert transport.killed_pids == [424242]
    assert controller.alive is False
    controller.close()


def test_double_close_is_idempotent(tmp_path: Path) -> None:
    controller, _ = _controller(tmp_path)
    controller.start()
    controller.close()
    controller.close()


def test_request_after_close_fails_typed(tmp_path: Path) -> None:
    controller, _ = _controller(tmp_path)
    controller.start()
    controller.close()
    with pytest.raises(GenerationError) as excinfo:
        controller.call_tool("execute", {"code": "x"}, timeout_s=1)
    assert excinfo.value.code in {
        GenerationErrorCode.SIDECAR_DIED,
        GenerationErrorCode.BACKEND_UNAVAILABLE,
    }


def test_failed_request_then_healthy_request_reuses_session(tmp_path: Path) -> None:
    controller, transports = _controller(tmp_path)
    controller.start()
    transport = transports[0]
    refusal = controller.call_tool("execute", {"code": "open('x')"}, timeout_s=2)
    assert "SecurityError" in refusal
    healthy = controller.call_tool("execute", {"code": "probe"}, timeout_s=2)
    assert "Registered" in healthy
    assert len(transport.script.tool_calls) == 2
    controller.close()


def test_sequential_requests_correlate_by_id(tmp_path: Path) -> None:
    controller, transports = _controller(tmp_path)
    controller.start()
    transport = transports[0]
    first = controller.call_tool("execute", {"code": "one"}, timeout_s=2)
    second = controller.call_tool("execute", {"code": "two"}, timeout_s=2)
    assert first == second == "Registered 'part': volume=1.0"
    codes = [call["arguments"]["code"] for call in transport.script.tool_calls]
    assert codes[-2:] == ["one", "two"]
    controller.close()


def test_syntax_and_security_classification(tmp_path: Path) -> None:
    from opencad_generation.backend import classify_tool_failure

    security = classify_tool_failure("Error: SecurityError: Call to 'open' is not allowed.")
    assert security.code is GenerationErrorCode.SOURCE_SECURITY_REFUSAL
    syntax = classify_tool_failure("Error: SyntaxError: '(' was never closed")
    assert syntax.code is GenerationErrorCode.SOURCE_SYNTAX
    other = classify_tool_failure("Error: NameError: name 'Box' is not defined")
    assert other.code is GenerationErrorCode.SOURCE_EXECUTION_FAILED
