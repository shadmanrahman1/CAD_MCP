from __future__ import annotations

import json
import queue
import socket
import threading
from typing import Any

import pytest
from opencad_protocol.dispatcher import DISPATCHER_PROBE_METHOD, DispatcherProbeResult
from opencad_protocol.document import DOCUMENT_GET_ACTIVE_METHOD
from opencad_protocol.envelope import ResponseEnvelope
from opencad_protocol.errors import BridgeErrorCode
from opencad_protocol.handshake import BridgeHandshakeResult
from opencad_protocol.version import BRIDGE_VERSION, PROTOCOL_VERSION
from OpenCADBridge.bridge_server import BridgeServerConfig, OpenCADBridgeServer
from OpenCADBridge.gui_dispatcher import (
    DispatcherRuntime,
    DispatcherRuntimeMetadata,
    DispatcherSubmissionError,
    MainThreadDispatcher,
)

TOKEN = "dispatcher-token"
DEFAULT_REQUEST_PARAMS = object()


class ManualRuntime:
    def __init__(self) -> None:
        self.emitted = threading.Event()
        self.emit_count = 0
        self.close_count = 0
        self.gui_thread_id: int | None = None

    def runtime(self) -> DispatcherRuntime:
        return DispatcherRuntime(
            emit=self.emit,
            is_gui_thread=self.is_gui_thread,
            metadata=self.metadata,
            close=self.close,
        )

    def emit(self) -> None:
        self.emit_count += 1
        self.emitted.set()

    def drain_as_gui(self, dispatcher: MainThreadDispatcher) -> None:
        self.gui_thread_id = threading.get_ident()
        dispatcher._drain_queued()

    def is_gui_thread(self) -> bool:
        return threading.get_ident() == self.gui_thread_id

    def metadata(self) -> DispatcherRuntimeMetadata:
        return DispatcherRuntimeMetadata(
            freecad_version="1.1.1",
            python_version="3.11.14",
            pyside_version="6.8.3",
            qt_version="6.8.3",
        )

    def close(self) -> None:
        self.close_count += 1


class AutoRuntime:
    def __init__(self) -> None:
        self._tasks: queue.Queue[object] = queue.Queue()
        self._ready = threading.Event()
        self.gui_thread_id: int | None = None
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        assert self._ready.wait(1)

    def runtime(self, dispatcher: MainThreadDispatcher) -> DispatcherRuntime:
        return DispatcherRuntime(
            emit=lambda: self._tasks.put(dispatcher._drain_queued),
            is_gui_thread=self.is_gui_thread,
            metadata=self.metadata,
            close=self.close,
        )

    def is_gui_thread(self) -> bool:
        return threading.get_ident() == self.gui_thread_id

    def metadata(self) -> DispatcherRuntimeMetadata:
        return DispatcherRuntimeMetadata(
            freecad_version="1.1.1",
            python_version="3.11.14",
            pyside_version="6.8.3",
            qt_version="6.8.3",
        )

    def close(self) -> None:
        self._tasks.put(None)
        self.thread.join(timeout=1)

    def _run(self) -> None:
        self.gui_thread_id = threading.get_ident()
        self._ready.set()
        while True:
            task = self._tasks.get()
            if task is None:
                return
            assert callable(task)
            task()


def make_dispatcher(
    runtime: ManualRuntime | AutoRuntime,
    *,
    queue_capacity: int = 8,
    operations: dict[str, Any] | None = None,
) -> MainThreadDispatcher:
    dispatcher = MainThreadDispatcher(queue_capacity=queue_capacity, operations=operations)
    if isinstance(runtime, AutoRuntime):
        dispatcher.attach_runtime(runtime.runtime(dispatcher))
    else:
        dispatcher.attach_runtime(runtime.runtime())
    dispatcher.start()
    return dispatcher


def run_submit_in_thread(
    dispatcher: MainThreadDispatcher,
    *,
    request_id: str = "request-1",
    operation: str = DISPATCHER_PROBE_METHOD,
    payload: dict[str, Any] | None = None,
    timeout_seconds: float = 1.0,
) -> tuple[threading.Thread, dict[str, Any]]:
    holder: dict[str, Any] = {}

    def target() -> None:
        try:
            holder["result"] = dispatcher.submit(
                operation=operation,
                payload=payload or {},
                request_id=request_id,
                timeout_seconds=timeout_seconds,
            )
        except DispatcherSubmissionError as exc:
            holder["error"] = exc

    thread = threading.Thread(target=target)
    thread.start()
    return thread, holder


def request_payload(
    method: str = DISPATCHER_PROBE_METHOD,
    request_id: str = "probe-1",
    params: Any = DEFAULT_REQUEST_PARAMS,
) -> bytes:
    request_params = {} if params is DEFAULT_REQUEST_PARAMS else params
    return (
        json.dumps(
            {
                "protocol_version": PROTOCOL_VERSION,
                "request_id": request_id,
                "session_token": TOKEN,
                "method": method,
                "params": request_params,
            }
        ).encode("utf-8")
        + b"\n"
    )


def raw_rpc(port: int, payload: bytes) -> dict[str, Any]:
    with socket.create_connection(("127.0.0.1", port), timeout=1) as sock:
        sock.settimeout(1)
        sock.sendall(payload)
        response = sock.recv(65_536)
    return json.loads(response.partition(b"\n")[0].decode("utf-8"))


def fake_metadata(session_id: str = "dispatcher-session") -> BridgeHandshakeResult:
    return BridgeHandshakeResult(
        protocol_version=PROTOCOL_VERSION,
        bridge_version=BRIDGE_VERSION,
        freecad_version="1.1.1",
        python_version="3.11.14",
        occt_version="7.8.1",
        session_id=session_id,
        capabilities=("health", "document_read"),
    )


def test_dispatcher_probe_runs_on_fake_gui_thread_from_worker_thread() -> None:
    runtime = ManualRuntime()
    dispatcher = make_dispatcher(runtime)
    thread, holder = run_submit_in_thread(dispatcher, request_id="probe-request")

    assert runtime.emitted.wait(1)
    runtime.drain_as_gui(dispatcher)
    thread.join(timeout=1)

    result = DispatcherProbeResult.model_validate(holder["result"])
    assert result.request_id == "probe-request"
    assert result.dispatcher_status == "ready"
    assert result.executed_on_gui_thread is True
    assert result.caller_was_gui_thread is False
    assert runtime.emit_count == 1
    assert dispatcher.pending_count == 0


def test_unknown_dispatch_operation_is_rejected_before_enqueue() -> None:
    runtime = ManualRuntime()
    dispatcher = make_dispatcher(runtime)

    with pytest.raises(DispatcherSubmissionError) as exc_info:
        dispatcher.submit(
            operation="document.get_active",
            payload={},
            request_id="request-1",
            timeout_seconds=1,
        )

    assert exc_info.value.error.code == BridgeErrorCode.UNKNOWN_DISPATCH_OPERATION
    assert dispatcher.queued_count == 0
    assert runtime.emit_count == 0


def test_invalid_probe_params_are_rejected_before_dispatch() -> None:
    runtime = ManualRuntime()
    dispatcher = make_dispatcher(runtime)

    with pytest.raises(DispatcherSubmissionError) as exc_info:
        dispatcher.submit(
            operation=DISPATCHER_PROBE_METHOD,
            payload={"unexpected": "not allowed"},
            request_id="bad-params",
            timeout_seconds=1,
        )

    assert exc_info.value.error.code == BridgeErrorCode.INVALID_DISPATCH_PARAMS
    assert exc_info.value.error.retryable is False
    assert dispatcher.queued_count == 0
    assert dispatcher.pending_count == 0
    assert runtime.emit_count == 0


def test_invalid_document_params_are_rejected_before_operation_lookup_or_enqueue() -> None:
    operation_count = 0

    def operation(_request: object) -> dict[str, Any]:
        nonlocal operation_count
        operation_count += 1
        return {}

    runtime = ManualRuntime()
    dispatcher = make_dispatcher(
        runtime,
        operations={DOCUMENT_GET_ACTIVE_METHOD: operation},
    )

    with pytest.raises(DispatcherSubmissionError) as exc_info:
        dispatcher.submit(
            operation=DOCUMENT_GET_ACTIVE_METHOD,
            payload={"unexpected": True},
            request_id="bad-document-params",
            timeout_seconds=1,
        )

    assert exc_info.value.error.code == BridgeErrorCode.INVALID_DISPATCH_PARAMS
    assert dispatcher.queued_count == 0
    assert dispatcher.pending_count == 0
    assert runtime.emit_count == 0
    assert operation_count == 0


def test_dispatcher_queue_full_is_bounded() -> None:
    runtime = ManualRuntime()
    dispatcher = make_dispatcher(runtime, queue_capacity=1)
    thread, holder = run_submit_in_thread(dispatcher, request_id="held-request")

    assert runtime.emitted.wait(1)
    with pytest.raises(DispatcherSubmissionError) as exc_info:
        dispatcher.submit(
            operation=DISPATCHER_PROBE_METHOD,
            payload={},
            request_id="second-request",
            timeout_seconds=1,
        )

    assert exc_info.value.error.code == BridgeErrorCode.DISPATCHER_QUEUE_FULL
    runtime.drain_as_gui(dispatcher)
    thread.join(timeout=1)
    assert "result" in holder


def test_dispatcher_timeout_discards_late_result() -> None:
    runtime = ManualRuntime()
    dispatcher = make_dispatcher(runtime)
    thread, holder = run_submit_in_thread(
        dispatcher,
        request_id="timeout-request",
        timeout_seconds=0.05,
    )

    assert runtime.emitted.wait(1)
    thread.join(timeout=1)
    error = holder["error"]
    assert isinstance(error, DispatcherSubmissionError)
    assert error.error.code == BridgeErrorCode.DISPATCHER_TIMEOUT
    assert error.states == ("queued", "timed_out_before_execution")

    runtime.drain_as_gui(dispatcher)
    assert dispatcher.pending_count == 0


def test_dispatcher_stop_cancels_queued_work_without_executing_operation() -> None:
    operation_count = 0

    def counted_operation(_request: object) -> dict[str, Any]:
        nonlocal operation_count
        operation_count += 1
        return {}

    runtime = ManualRuntime()
    dispatcher = make_dispatcher(
        runtime,
        operations={DISPATCHER_PROBE_METHOD: counted_operation},
    )
    thread, holder = run_submit_in_thread(dispatcher, timeout_seconds=1)

    assert runtime.emitted.wait(1)
    dispatcher.stop()
    thread.join(timeout=1)

    error = holder["error"]
    assert isinstance(error, DispatcherSubmissionError)
    assert error.error.code == BridgeErrorCode.DISPATCHER_CANCELLED
    assert error.states == ("queued", "cancelled_before_execution")
    assert operation_count == 0
    assert runtime.close_count == 1


def test_executing_timeout_abandons_late_result_without_success() -> None:
    started = threading.Event()
    release = threading.Event()

    def blocking_operation(request: object) -> dict[str, Any]:
        del request
        started.set()
        assert release.wait(1)
        return {
            "request_id": "timeout-executing",
            "dispatcher_status": "ready",
            "executed_on_gui_thread": True,
            "caller_was_gui_thread": False,
            "dispatcher_protocol_version": "dispatcher/0.1",
            "freecad_version": "1.1.1",
            "python_version": "3.11.14",
            "pyside_version": "6.8.3",
            "qt_version": "6.8.3",
        }

    runtime = AutoRuntime()
    dispatcher = make_dispatcher(
        runtime,
        operations={DISPATCHER_PROBE_METHOD: blocking_operation},
    )
    thread, holder = run_submit_in_thread(
        dispatcher,
        request_id="timeout-executing",
        timeout_seconds=0.05,
    )

    assert started.wait(1)
    thread.join(timeout=1)
    error = holder["error"]
    assert isinstance(error, DispatcherSubmissionError)
    assert error.error.code == BridgeErrorCode.DISPATCHER_TIMEOUT
    assert error.states == ("queued", "executing", "result_abandoned")
    assert "result" not in holder

    release.set()
    runtime.close()
    assert dispatcher.pending_count == 0


def test_stop_while_executing_reports_result_abandoned_not_cancelled() -> None:
    started = threading.Event()
    release = threading.Event()

    def blocking_operation(_request: object) -> dict[str, Any]:
        started.set()
        assert release.wait(1)
        return {}

    runtime = AutoRuntime()
    dispatcher = make_dispatcher(
        runtime,
        operations={DISPATCHER_PROBE_METHOD: blocking_operation},
    )
    thread, holder = run_submit_in_thread(dispatcher, timeout_seconds=1)

    assert started.wait(1)
    dispatcher.stop()
    thread.join(timeout=1)
    error = holder["error"]
    assert isinstance(error, DispatcherSubmissionError)
    assert error.error.code == BridgeErrorCode.DISPATCHER_RESULT_ABANDONED
    assert error.states == ("queued", "executing", "result_abandoned")

    release.set()


def test_dispatcher_shutdown_rejects_new_work() -> None:
    runtime = ManualRuntime()
    dispatcher = make_dispatcher(runtime)
    dispatcher.stop()

    with pytest.raises(DispatcherSubmissionError) as exc_info:
        dispatcher.submit(
            operation=DISPATCHER_PROBE_METHOD,
            payload={},
            request_id="after-stop",
            timeout_seconds=1,
        )

    assert exc_info.value.error.code == BridgeErrorCode.FREECAD_SHUTTING_DOWN


def test_stopped_dispatcher_instance_cannot_restart() -> None:
    runtime = ManualRuntime()
    dispatcher = make_dispatcher(runtime)
    dispatcher.stop()

    with pytest.raises(RuntimeError, match="cannot be restarted"):
        dispatcher.start()


def test_gui_execution_exception_is_sanitized() -> None:
    def broken_operation(_request: object) -> dict[str, Any]:
        raise RuntimeError("secret path F:\\private\\token.txt")

    runtime = ManualRuntime()
    dispatcher = make_dispatcher(
        runtime,
        operations={DISPATCHER_PROBE_METHOD: broken_operation},
    )
    thread, holder = run_submit_in_thread(dispatcher)

    assert runtime.emitted.wait(1)
    runtime.drain_as_gui(dispatcher)
    thread.join(timeout=1)

    error = holder["error"]
    assert isinstance(error, DispatcherSubmissionError)
    assert error.error.code == BridgeErrorCode.GUI_THREAD_EXECUTION_FAILED
    assert "secret" not in error.error.message.lower()
    assert "token" not in error.error.message.lower()


def test_dispatcher_repeated_start_stop_is_idempotent() -> None:
    runtime = ManualRuntime()
    dispatcher = make_dispatcher(runtime)

    dispatcher.start()
    dispatcher.stop()
    dispatcher.stop()

    assert runtime.close_count == 1


def test_old_generation_late_result_cannot_overwrite_new_dispatcher_result() -> None:
    started = threading.Event()
    release = threading.Event()

    def old_blocking_operation(_request: object) -> dict[str, Any]:
        started.set()
        assert release.wait(1)
        return {
            "request_id": "same-request",
            "dispatcher_status": "ready",
            "executed_on_gui_thread": True,
            "caller_was_gui_thread": False,
            "dispatcher_protocol_version": "dispatcher/0.1",
            "freecad_version": "old",
            "python_version": "3.11.14",
            "pyside_version": "6.8.3",
            "qt_version": "6.8.3",
        }

    old_runtime = AutoRuntime()
    old_dispatcher = make_dispatcher(
        old_runtime,
        operations={DISPATCHER_PROBE_METHOD: old_blocking_operation},
    )
    old_thread, old_holder = run_submit_in_thread(
        old_dispatcher,
        request_id="same-request",
        timeout_seconds=0.05,
    )
    assert started.wait(1)
    old_thread.join(timeout=1)

    new_runtime = ManualRuntime()
    new_dispatcher = make_dispatcher(new_runtime)
    assert old_dispatcher.generation_id != new_dispatcher.generation_id
    new_thread, new_holder = run_submit_in_thread(new_dispatcher, request_id="same-request")
    assert new_runtime.emitted.wait(1)
    new_runtime.drain_as_gui(new_dispatcher)
    new_thread.join(timeout=1)

    release.set()
    old_runtime.close()

    old_error = old_holder["error"]
    new_result = DispatcherProbeResult.model_validate(new_holder["result"])
    assert isinstance(old_error, DispatcherSubmissionError)
    assert old_error.states == ("queued", "executing", "result_abandoned")
    assert new_result.request_id == "same-request"
    assert new_result.freecad_version == "1.1.1"


def test_concurrent_requests_do_not_cross_deliver_results() -> None:
    runtime = ManualRuntime()
    dispatcher = make_dispatcher(runtime)
    first_thread, first_holder = run_submit_in_thread(dispatcher, request_id="first")
    second_thread, second_holder = run_submit_in_thread(dispatcher, request_id="second")

    assert runtime.emitted.wait(1)
    runtime.drain_as_gui(dispatcher)
    first_thread.join(timeout=1)
    second_thread.join(timeout=1)

    first = DispatcherProbeResult.model_validate(first_holder["result"])
    second = DispatcherProbeResult.model_validate(second_holder["result"])
    assert {first.request_id, second.request_id} == {"first", "second"}


def test_bridge_dispatcher_probe_round_trip() -> None:
    runtime = AutoRuntime()
    dispatcher = make_dispatcher(runtime)
    config = BridgeServerConfig(port=0, session_token=TOKEN, session_id="dispatcher-session")
    server = OpenCADBridgeServer(
        config,
        metadata_provider=lambda: fake_metadata(config.session_id),
        dispatcher=dispatcher,
    )
    server.start()
    try:
        response = ResponseEnvelope.model_validate(raw_rpc(server.port, request_payload()))
    finally:
        server.stop()
        dispatcher.stop()

    assert response.ok is True
    assert response.result is not None
    result = DispatcherProbeResult.model_validate(response.result)
    assert result.request_id == "probe-1"
    assert result.executed_on_gui_thread is True
    assert result.caller_was_gui_thread is False


def test_bridge_dispatcher_probe_preserves_omitted_params_default() -> None:
    runtime = AutoRuntime()
    dispatcher = make_dispatcher(runtime)
    config = BridgeServerConfig(port=0, session_token=TOKEN, session_id="dispatcher-session")
    server = OpenCADBridgeServer(
        config,
        metadata_provider=lambda: fake_metadata(config.session_id),
        dispatcher=dispatcher,
    )
    payload = json.loads(request_payload())
    payload.pop("params")
    server.start()
    try:
        response = ResponseEnvelope.model_validate(
            raw_rpc(server.port, json.dumps(payload).encode("utf-8") + b"\n")
        )
    finally:
        server.stop()
        dispatcher.stop()

    assert response.ok is True
    assert response.result is not None
    result = DispatcherProbeResult.model_validate(response.result)
    assert result.request_id == "probe-1"
    assert result.executed_on_gui_thread is True


def test_bridge_dispatcher_probe_without_dispatcher_is_structured_unavailable() -> None:
    config = BridgeServerConfig(port=0, session_token=TOKEN, session_id="dispatcher-session")
    server = OpenCADBridgeServer(
        config,
        metadata_provider=lambda: fake_metadata(config.session_id),
    )
    server.start()
    try:
        response = ResponseEnvelope.model_validate(raw_rpc(server.port, request_payload()))
    finally:
        server.stop()

    assert response.ok is False
    assert response.error is not None
    assert response.error.code == BridgeErrorCode.DISPATCHER_UNAVAILABLE


def test_bridge_rejects_invalid_probe_params_before_gui_dispatch() -> None:
    runtime = ManualRuntime()
    dispatcher = make_dispatcher(runtime)
    config = BridgeServerConfig(port=0, session_token=TOKEN, session_id="dispatcher-session")
    server = OpenCADBridgeServer(
        config,
        metadata_provider=lambda: fake_metadata(config.session_id),
        dispatcher=dispatcher,
    )
    server.start()
    try:
        responses = [
            ResponseEnvelope.model_validate(
                raw_rpc(
                    server.port,
                    request_payload(
                        request_id=f"invalid-probe-{index}",
                        params=params,
                    ),
                )
            )
            for index, params in enumerate(
                (
                    {"unexpected": "not allowed"},
                    None,
                    [],
                    "probe",
                )
            )
        ]
    finally:
        server.stop()
        dispatcher.stop()

    for index, response in enumerate(responses):
        assert response.request_id == f"invalid-probe-{index}"
        assert response.ok is False
        assert response.error is not None
        assert response.error.code == BridgeErrorCode.INVALID_DISPATCH_PARAMS
        assert response.error.retryable is False
    assert dispatcher.queued_count == 0
    assert dispatcher.pending_count == 0
    assert runtime.emit_count == 0
