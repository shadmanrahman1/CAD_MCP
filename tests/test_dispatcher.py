from __future__ import annotations

import json
import queue
import socket
import threading
from dataclasses import dataclass, replace
from typing import Any

import pytest
from opencad_protocol.dependency_graph import DependencyGraphSummary
from opencad_protocol.dependency_inspection import (
    DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD,
)
from opencad_protocol.dispatcher import DISPATCHER_PROBE_METHOD, DispatcherProbeResult
from opencad_protocol.document import DOCUMENT_GET_ACTIVE_METHOD
from opencad_protocol.envelope import ResponseEnvelope
from opencad_protocol.errors import BridgeErrorCode
from opencad_protocol.handshake import BridgeHandshakeResult
from opencad_protocol.inspection import DocumentSummary
from opencad_protocol.object_listing import (
    DOCUMENT_LIST_OBJECTS_METHOD,
    ObjectSummaryCollection,
)
from opencad_protocol.version import BRIDGE_VERSION, PROTOCOL_VERSION
from OpenCADBridge.bridge_server import BridgeServerConfig, OpenCADBridgeServer
from OpenCADBridge.dependency_cleanup import (
    GraphPreparedStateChange,
    TargetReferenceLease,
)
from OpenCADBridge.dependency_graph_adapter import (
    create_document_get_dependency_graph_operation,
)
from OpenCADBridge.document_lifecycle import DocumentLifecycleTracker
from OpenCADBridge.generation_state import (
    BridgeGenerationState,
    BridgeGenerationStateCoordinator,
)
from OpenCADBridge.gui_dispatcher import (
    DispatcherRuntime,
    DispatcherRuntimeMetadata,
    DispatcherSubmissionError,
    MainThreadDispatcher,
    PreparedDispatchResult,
)
from OpenCADBridge.identity_session import IdentitySession
from OpenCADBridge.object_listing_adapter import (
    create_document_list_objects_operation,
)
from OpenCADBridge.readonly_adapter import create_document_get_active_operation

TOKEN = "dispatcher-token"
DEFAULT_REQUEST_PARAMS = object()


@dataclass
class _PreparedChange:
    coordinator: BridgeGenerationStateCoordinator
    base_state: BridgeGenerationState
    next_state: BridgeGenerationState
    discarded: int = 0
    released: int = 0

    def discard(self) -> None:
        self.discarded += 1

    def release_after_commit(self) -> None:
        self.released += 1


class _CleanupReference:
    def __init__(self) -> None:
        self.clear_count = 0

    def __call__(self) -> None:
        return None

    def clear(self) -> None:
        self.clear_count += 1


@dataclass(frozen=True)
class _CleanupHandle:
    object_ref: _CleanupReference
    provisional: bool = True


def _graph_change(
    coordinator: BridgeGenerationStateCoordinator,
) -> tuple[GraphPreparedStateChange, _PreparedChange, _CleanupReference]:
    base = coordinator.state
    inner = _PreparedChange(
        coordinator=coordinator,
        base_state=base,
        next_state=replace(base, revision=base.revision + 1),
    )
    target = _CleanupReference()
    target_lease = TargetReferenceLease()
    target_lease.add(_CleanupHandle(target))
    wrapper = GraphPreparedStateChange(inner, target_lease)
    assert target_lease.transfer_to_graph()
    return wrapper, inner, target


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


def test_invalid_dependency_params_are_rejected_before_operation_lookup_or_enqueue() -> None:
    operation_count = 0

    def operation(_request: object) -> dict[str, Any]:
        nonlocal operation_count
        operation_count += 1
        return {}

    runtime = ManualRuntime()
    dispatcher = make_dispatcher(
        runtime,
        operations={DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD: operation},
    )

    with pytest.raises(DispatcherSubmissionError) as exc_info:
        dispatcher.submit(
            operation=DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD,
            payload={"unexpected": True},
            request_id="bad-dependency-params",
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


def test_prepared_completion_commits_state_and_result_as_one_terminal_decision() -> None:
    coordinator = BridgeGenerationStateCoordinator()
    base = coordinator.state
    change = _PreparedChange(
        coordinator=coordinator,
        base_state=base,
        next_state=replace(base, revision=base.revision + 1),
    )

    def prepared_operation(_request: object) -> PreparedDispatchResult:
        return PreparedDispatchResult(
            result={"committed": True},
            encoded_line=b"success\n",
            conflict_result={"committed": False},
            conflict_encoded_line=b"conflict\n",
            state_change=change,
        )

    runtime = AutoRuntime()
    dispatcher = make_dispatcher(
        runtime,
        operations={DISPATCHER_PROBE_METHOD: prepared_operation},
    )

    submission = dispatcher.submit_with_metadata(
        operation=DISPATCHER_PROBE_METHOD,
        payload={},
        request_id="prepared-success",
        timeout_seconds=1,
    )

    assert submission.result == {"committed": True}
    assert submission.encoded_line == b"success\n"
    assert coordinator.state is change.next_state
    assert change.released == 1
    assert change.discarded == 0
    dispatcher.stop()


def test_executing_timeout_wins_before_prepared_commit_and_discards_state() -> None:
    started = threading.Event()
    release = threading.Event()
    coordinator = BridgeGenerationStateCoordinator()
    base = coordinator.state
    change = _PreparedChange(
        coordinator=coordinator,
        base_state=base,
        next_state=replace(base, revision=base.revision + 1),
    )

    def delayed_prepared(_request: object) -> PreparedDispatchResult:
        started.set()
        assert release.wait(1)
        return PreparedDispatchResult(
            result={"committed": True},
            encoded_line=b"success\n",
            conflict_result={"committed": False},
            conflict_encoded_line=b"conflict\n",
            state_change=change,
        )

    runtime = AutoRuntime()
    dispatcher = make_dispatcher(
        runtime,
        operations={DISPATCHER_PROBE_METHOD: delayed_prepared},
    )
    thread, holder = run_submit_in_thread(
        dispatcher,
        request_id="prepared-timeout",
        timeout_seconds=0.05,
    )

    assert started.wait(1)
    thread.join(timeout=1)
    error = holder["error"]
    assert isinstance(error, DispatcherSubmissionError)
    assert error.states == ("queued", "executing", "result_abandoned")
    assert coordinator.state is base

    release.set()
    runtime.close()
    assert coordinator.state is base
    assert change.discarded == 1
    assert change.released == 0


def test_prepared_revision_conflict_returns_bounded_domain_conflict_without_swap() -> None:
    coordinator = BridgeGenerationStateCoordinator()
    base = coordinator.state
    change = _PreparedChange(
        coordinator=coordinator,
        base_state=base,
        next_state=replace(base, revision=base.revision + 1),
    )
    competing = replace(base, revision=base.revision + 1)
    assert coordinator.replace_if_current(base, competing)

    def conflicted_operation(_request: object) -> PreparedDispatchResult:
        return PreparedDispatchResult(
            result={"committed": True},
            encoded_line=b"success\n",
            conflict_result={"code": "identity_generation_failed"},
            conflict_encoded_line=b"conflict\n",
            state_change=change,
        )

    runtime = AutoRuntime()
    dispatcher = make_dispatcher(
        runtime,
        operations={DISPATCHER_PROBE_METHOD: conflicted_operation},
    )
    submission = dispatcher.submit_with_metadata(
        operation=DISPATCHER_PROBE_METHOD,
        payload={},
        request_id="prepared-conflict",
        timeout_seconds=1,
    )

    assert submission.result == {"code": "identity_generation_failed"}
    assert submission.encoded_line == b"conflict\n"
    assert coordinator.state is competing
    assert change.discarded == 1
    dispatcher.stop()


def test_graph_prepared_success_releases_inner_and_target_once() -> None:
    coordinator = BridgeGenerationStateCoordinator()
    wrapper, inner, target = _graph_change(coordinator)

    def prepared_operation(_request: object) -> PreparedDispatchResult:
        return PreparedDispatchResult(
            result={"committed": True},
            encoded_line=b"success\n",
            conflict_result={"committed": False},
            conflict_encoded_line=b"conflict\n",
            state_change=wrapper,
        )

    runtime = AutoRuntime()
    dispatcher = make_dispatcher(
        runtime,
        operations={DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD: prepared_operation},
    )

    submission = dispatcher.submit_with_metadata(
        operation=DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD,
        payload={},
        request_id="graph-prepared-success",
        timeout_seconds=1,
    )
    wrapper.release_after_commit()
    wrapper.discard()

    assert submission.result == {"committed": True}
    assert coordinator.state is inner.next_state
    assert inner.released == 1
    assert inner.discarded == 0
    assert target.clear_count == 1
    dispatcher.stop()


def test_graph_prepared_conflict_discards_inner_and_target_once() -> None:
    coordinator = BridgeGenerationStateCoordinator()
    wrapper, inner, target = _graph_change(coordinator)
    competing = replace(coordinator.state, revision=coordinator.state.revision + 1)
    assert coordinator.replace_if_current(coordinator.state, competing)

    def prepared_operation(_request: object) -> PreparedDispatchResult:
        return PreparedDispatchResult(
            result={"committed": True},
            encoded_line=b"success\n",
            conflict_result={"code": "dependency_snapshot_unstable"},
            conflict_encoded_line=b"conflict\n",
            state_change=wrapper,
        )

    runtime = AutoRuntime()
    dispatcher = make_dispatcher(
        runtime,
        operations={DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD: prepared_operation},
    )

    submission = dispatcher.submit_with_metadata(
        operation=DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD,
        payload={},
        request_id="graph-prepared-conflict",
        timeout_seconds=1,
    )
    wrapper.discard()

    assert submission.result == {"code": "dependency_snapshot_unstable"}
    assert coordinator.state is competing
    assert inner.discarded == 1
    assert inner.released == 0
    assert target.clear_count == 1
    dispatcher.stop()


def test_graph_prepared_executing_timeout_discards_inner_and_target_once() -> None:
    coordinator = BridgeGenerationStateCoordinator()
    wrapper, inner, target = _graph_change(coordinator)
    started = threading.Event()
    release = threading.Event()

    def prepared_operation(_request: object) -> PreparedDispatchResult:
        started.set()
        assert release.wait(1)
        return PreparedDispatchResult(
            result={"committed": True},
            encoded_line=b"success\n",
            conflict_result={"code": "dependency_snapshot_unstable"},
            conflict_encoded_line=b"conflict\n",
            state_change=wrapper,
        )

    runtime = AutoRuntime()
    dispatcher = make_dispatcher(
        runtime,
        operations={DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD: prepared_operation},
    )
    thread, holder = run_submit_in_thread(
        dispatcher,
        operation=DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD,
        request_id="graph-prepared-timeout",
        timeout_seconds=0.05,
    )

    assert started.wait(1)
    thread.join(timeout=1)
    assert isinstance(holder["error"], DispatcherSubmissionError)
    release.set()
    dispatcher.stop()
    wrapper.discard()

    assert coordinator.state is inner.base_state
    assert inner.discarded == 1
    assert inner.released == 0
    assert target.clear_count == 1


def test_graph_prepared_stop_discards_inner_and_target_once() -> None:
    coordinator = BridgeGenerationStateCoordinator()
    wrapper, inner, target = _graph_change(coordinator)
    started = threading.Event()
    release = threading.Event()

    def prepared_operation(_request: object) -> PreparedDispatchResult:
        started.set()
        assert release.wait(1)
        return PreparedDispatchResult(
            result={"committed": True},
            encoded_line=b"success\n",
            conflict_result={"code": "dependency_snapshot_unstable"},
            conflict_encoded_line=b"conflict\n",
            state_change=wrapper,
        )

    runtime = AutoRuntime()
    dispatcher = make_dispatcher(
        runtime,
        operations={DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD: prepared_operation},
    )
    submit_thread, holder = run_submit_in_thread(
        dispatcher,
        operation=DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD,
        request_id="graph-prepared-stop",
        timeout_seconds=2,
    )
    assert started.wait(1)
    stop_thread = threading.Thread(target=dispatcher.stop)
    stop_thread.start()
    submit_thread.join(timeout=1)
    assert isinstance(holder["error"], DispatcherSubmissionError)

    release.set()
    stop_thread.join(timeout=2)
    wrapper.release_after_commit()
    wrapper.discard()

    assert coordinator.state is inner.base_state
    assert inner.discarded == 1
    assert inner.released == 0
    assert target.clear_count == 1


def test_wait_false_after_prepared_commit_observes_success_not_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coordinator = BridgeGenerationStateCoordinator()
    base = coordinator.state
    change = _PreparedChange(
        coordinator=coordinator,
        base_state=base,
        next_state=replace(base, revision=base.revision + 1),
    )

    def prepared_operation(_request: object) -> PreparedDispatchResult:
        return PreparedDispatchResult(
            result={"committed": True},
            encoded_line=b"success\n",
            conflict_result={"committed": False},
            conflict_encoded_line=b"conflict\n",
            state_change=change,
        )

    runtime = AutoRuntime()
    dispatcher = make_dispatcher(
        runtime,
        operations={DISPATCHER_PROBE_METHOD: prepared_operation},
    )
    original_wait = threading.Event.wait
    caller_thread = threading.get_ident()

    def false_after_wait(event: threading.Event, timeout: float | None = None) -> bool:
        result = original_wait(event, timeout)
        if threading.get_ident() == caller_thread:
            return False
        return result

    monkeypatch.setattr(threading.Event, "wait", false_after_wait)
    submission = dispatcher.submit_with_metadata(
        operation=DISPATCHER_PROBE_METHOD,
        payload={},
        request_id="prepared-false-wait",
        timeout_seconds=1,
    )

    assert submission.result == {"committed": True}
    assert coordinator.state is change.next_state
    monkeypatch.undo()
    dispatcher.stop()


def test_stop_wins_before_prepared_commit_and_discards_without_state_swap() -> None:
    started = threading.Event()
    release = threading.Event()
    coordinator = BridgeGenerationStateCoordinator()
    base = coordinator.state
    change = _PreparedChange(
        coordinator=coordinator,
        base_state=base,
        next_state=replace(base, revision=base.revision + 1),
    )

    def delayed_prepared(_request: object) -> PreparedDispatchResult:
        started.set()
        assert release.wait(2)
        return PreparedDispatchResult(
            result={"committed": True},
            encoded_line=b"success\n",
            conflict_result={"committed": False},
            conflict_encoded_line=b"conflict\n",
            state_change=change,
        )

    runtime = AutoRuntime()
    dispatcher = make_dispatcher(
        runtime,
        operations={DISPATCHER_PROBE_METHOD: delayed_prepared},
    )
    submit_thread, holder = run_submit_in_thread(dispatcher, timeout_seconds=2)
    assert started.wait(1)

    stop_thread = threading.Thread(target=dispatcher.stop)
    stop_thread.start()
    submit_thread.join(timeout=1)
    error = holder["error"]
    assert isinstance(error, DispatcherSubmissionError)
    assert error.error.code == BridgeErrorCode.DISPATCHER_RESULT_ABANDONED
    assert coordinator.state is base

    release.set()
    stop_thread.join(timeout=2)
    assert change.discarded == 1
    assert coordinator.state is base


def test_lifecycle_revision_change_beats_prepared_commit_with_conflict_result() -> None:
    started = threading.Event()
    release = threading.Event()
    coordinator = BridgeGenerationStateCoordinator()
    base = coordinator.state
    change = _PreparedChange(
        coordinator=coordinator,
        base_state=base,
        next_state=replace(base, revision=base.revision + 1),
    )

    def delayed_prepared(_request: object) -> PreparedDispatchResult:
        started.set()
        assert release.wait(1)
        return PreparedDispatchResult(
            result={"committed": True},
            encoded_line=b"success\n",
            conflict_result={"code": "identity_generation_failed"},
            conflict_encoded_line=b"conflict\n",
            state_change=change,
        )

    runtime = AutoRuntime()
    dispatcher = make_dispatcher(
        runtime,
        operations={DISPATCHER_PROBE_METHOD: delayed_prepared},
    )
    thread, holder = run_submit_in_thread(dispatcher)
    assert started.wait(1)
    coordinator.fail_capabilities(document=False, objects=True)
    revised = coordinator.state
    release.set()
    thread.join(timeout=1)

    assert holder["result"] == {"code": "identity_generation_failed"}
    assert coordinator.state is revised
    assert change.discarded == 1
    dispatcher.stop()


def test_mixed_006c_006d_006e_operations_share_coordinator_without_deadlock() -> None:
    class ViewObject:
        Visibility = True

    class Document:
        Name = "MixedDocument"
        Label = "Mixed document"

        def __init__(self) -> None:
            self.Objects: list[Any] = []

        def isModified(self) -> bool:  # noqa: N802
            return False

        def getObject(self, name: str) -> Any | None:  # noqa: N802
            return next((item for item in self.Objects if item.Name == name), None)

    class Object:
        Name = "MixedObject"
        Label = "Mixed object"
        TypeId = "Part::Feature"

        def __init__(self, document: Document) -> None:
            self.Document = document
            self.ViewObject = ViewObject()
            self.OutList: list[Object] = []

    class FreeCAD:
        def __init__(self) -> None:
            self.document = Document()
            self.document.Objects.append(Object(self.document))

        def activeDocument(self) -> Document:  # noqa: N802
            return self.document

        def listDocuments(self) -> dict[str, Document]:  # noqa: N802
            return {self.document.Name: self.document}

    freecad = FreeCAD()
    bound_operations: dict[str, Any] = {}
    runtime_state: dict[str, Any] = {}
    random_counter = 0

    def random_bytes(size: int) -> bytes:
        nonlocal random_counter
        random_counter += 1
        return random_counter.to_bytes(size, "big")

    def ensure_operations() -> dict[str, Any]:
        if bound_operations:
            return bound_operations
        tracker = DocumentLifecycleTracker()
        tracker.activate(object_backed=True)
        session = IdentitySession(
            lifecycle_tracker=tracker,
            random_bytes=random_bytes,
        )
        runtime_state["tracker"] = tracker
        runtime_state["session"] = session
        bound_operations[DOCUMENT_GET_ACTIVE_METHOD] = create_document_get_active_operation(
            freecad, session
        )
        bound_operations[DOCUMENT_LIST_OBJECTS_METHOD] = create_document_list_objects_operation(
            freecad, session, tracker
        )
        bound_operations[DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD] = (
            create_document_get_dependency_graph_operation(
                freecad,
                session,
                tracker,
            )
        )
        return bound_operations

    def active_operation(request: Any) -> Any:
        return ensure_operations()[DOCUMENT_GET_ACTIVE_METHOD](request)

    def object_operation(request: Any) -> Any:
        return ensure_operations()[DOCUMENT_LIST_OBJECTS_METHOD](request)

    def dependency_operation(request: Any) -> Any:
        return ensure_operations()[DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD](request)

    runtime = AutoRuntime()
    dispatcher = make_dispatcher(
        runtime,
        operations={
            DOCUMENT_GET_ACTIVE_METHOD: active_operation,
            DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD: dependency_operation,
            DOCUMENT_LIST_OBJECTS_METHOD: object_operation,
        },
    )
    active_thread, active_holder = run_submit_in_thread(
        dispatcher,
        operation=DOCUMENT_GET_ACTIVE_METHOD,
        request_id="mixed-active",
    )
    object_thread, object_holder = run_submit_in_thread(
        dispatcher,
        operation=DOCUMENT_LIST_OBJECTS_METHOD,
        request_id="mixed-objects",
    )
    dependency_thread, dependency_holder = run_submit_in_thread(
        dispatcher,
        operation=DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD,
        request_id="mixed-dependencies",
    )
    active_thread.join(timeout=2)
    object_thread.join(timeout=2)
    dependency_thread.join(timeout=2)

    assert not active_thread.is_alive()
    assert not object_thread.is_alive()
    assert not dependency_thread.is_alive()
    assert "error" not in active_holder
    assert "error" not in object_holder
    assert "error" not in dependency_holder
    active = DocumentSummary.model_validate(active_holder["result"])
    objects = ObjectSummaryCollection.model_validate(object_holder["result"])
    graph = DependencyGraphSummary.model_validate(dependency_holder["result"])
    assert active.document_id == objects.document_id == graph.document_id
    assert active.identity_session_id == objects.identity_session_id
    assert len({active.snapshot_id, objects.snapshot_id, graph.snapshot_id}) == 3
    assert len(objects.objects) == 1
    assert graph.nodes[0].object_id == objects.objects[0].object_id

    repeated = ObjectSummaryCollection.model_validate(
        dispatcher.submit(
            operation=DOCUMENT_LIST_OBJECTS_METHOD,
            payload={},
            request_id="mixed-objects-repeat",
            timeout_seconds=1,
        )
    )
    assert repeated.document_id == objects.document_id
    assert repeated.objects[0].object_id == objects.objects[0].object_id
    assert repeated.snapshot_id not in {
        active.snapshot_id,
        objects.snapshot_id,
        graph.snapshot_id,
    }
    tracker = runtime_state["tracker"]
    assert tracker.coordinator.state.active
    dispatcher.stop()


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
