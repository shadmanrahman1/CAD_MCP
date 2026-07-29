"""Qt-backed FreeCAD GUI-thread dispatcher for internal bridge operations."""

from __future__ import annotations

import contextlib
import platform
import threading
import time
import uuid
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Any, Protocol

from opencad_protocol.dependency_inspection import (
    DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD,
    DocumentGetDependencyGraphRequest,
)
from opencad_protocol.dispatcher import (
    DISPATCHER_PROBE_METHOD,
    DISPATCHER_PROTOCOL_VERSION,
    DispatcherProbeRequest,
    DispatcherProbeResult,
)
from opencad_protocol.document import DOCUMENT_GET_ACTIVE_METHOD, DocumentGetActiveRequest
from opencad_protocol.errors import BridgeErrorCode, ErrorDetails
from opencad_protocol.object_listing import (
    DOCUMENT_LIST_OBJECTS_METHOD,
    DocumentListObjectsRequest,
)
from opencad_protocol.validation import ProtocolValidationError

DEFAULT_DISPATCH_QUEUE_CAPACITY = 8
DEFAULT_DISPATCH_SHUTDOWN_TIMEOUT_SECONDS = 1.0


class DispatchState(str, Enum):
    QUEUED = "queued"
    EXECUTING = "executing"
    COMMITTING = "committing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED_BEFORE_EXECUTION = "cancelled_before_execution"
    TIMED_OUT_BEFORE_EXECUTION = "timed_out_before_execution"
    RESULT_ABANDONED = "result_abandoned"


class DispatcherLifecycleState(str, Enum):
    CREATED = "created"
    RUNNING = "running"
    STOPPING = "stopping"
    STOPPED = "stopped"


@dataclass(frozen=True)
class DispatcherRuntimeMetadata:
    freecad_version: str
    python_version: str
    pyside_version: str
    qt_version: str


@dataclass(frozen=True)
class DispatchRequest:
    request_id: str
    dispatch_id: str
    generation_id: str
    operation: str
    payload: dict[str, Any]
    caller_was_gui_thread: bool
    deadline: float


class PreparedStateChange(Protocol):
    @property
    def coordinator(self) -> Any: ...

    @property
    def base_state(self) -> Any: ...

    @property
    def next_state(self) -> Any: ...

    def discard(self) -> None: ...

    def release_after_commit(self) -> None: ...


@dataclass(frozen=True)
class PreparedDispatchResult:
    result: dict[str, Any]
    encoded_line: bytes
    conflict_result: dict[str, Any]
    conflict_encoded_line: bytes
    state_change: PreparedStateChange


DispatchOperation = Callable[
    [DispatchRequest],
    dict[str, Any] | PreparedDispatchResult,
]


@dataclass(frozen=True)
class DispatchSubmission:
    result: dict[str, Any]
    encoded_line: bytes | None = None


@dataclass(frozen=True)
class _CompletionObservation:
    result: dict[str, Any] | None
    encoded_line: bytes | None
    error: ErrorDetails | None
    state: DispatchState


@dataclass(frozen=True)
class _QueuedRequest:
    request: DispatchRequest
    completion: _DispatchCompletion


@dataclass(frozen=True)
class DispatcherRuntime:
    emit: Callable[[], None]
    is_gui_thread: Callable[[], bool]
    metadata: Callable[[], DispatcherRuntimeMetadata]
    close: Callable[[], None]
    owner: Any | None = None


class DispatcherSubmissionError(RuntimeError):
    """Raised when a dispatch request cannot produce a successful result."""

    def __init__(
        self,
        error: ErrorDetails,
        *,
        dispatch_id: str | None = None,
        states: tuple[str, ...] = (),
    ) -> None:
        super().__init__(error.message)
        self.error = error
        self.dispatch_id = dispatch_id
        self.states = states


class _DispatchCompletion:
    def __init__(self) -> None:
        self.event = threading.Event()
        self._lock = threading.Lock()
        self.state = DispatchState.QUEUED
        self.result: dict[str, Any] | None = None
        self.encoded_line: bytes | None = None
        self.error: ErrorDetails | None = None
        self.history: list[DispatchState] = [DispatchState.QUEUED]

    @property
    def states(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(state.value for state in self.history)

    def is_terminal(self) -> bool:
        with self._lock:
            return self._is_terminal_locked()

    def begin_executing(self) -> bool:
        with self._lock:
            if self._is_terminal_locked():
                return False
            self.state = DispatchState.EXECUTING
            self.history.append(self.state)
            return True

    def complete(self, result: dict[str, Any]) -> bool:
        with self._lock:
            if self._is_terminal_locked():
                return False
            self.state = DispatchState.COMPLETED
            self.result = result
            self.history.append(self.state)
            self.event.set()
            return True

    def complete_prepared(
        self,
        prepared: PreparedDispatchResult,
        request: DispatchRequest,
        current_generation_id: str,
    ) -> bool:
        committed = False
        discard = False
        with self._lock:
            if self._is_terminal_locked():
                discard = True
            elif (
                self.state != DispatchState.EXECUTING
                or request.generation_id != current_generation_id
            ):
                self.state = DispatchState.RESULT_ABANDONED
                self.error = _result_abandoned_error()
                self.history.append(self.state)
                self.event.set()
                discard = True
            elif time.monotonic() >= request.deadline:
                self.state = DispatchState.RESULT_ABANDONED
                self.error = _dispatcher_timeout_error()
                self.history.append(self.state)
                self.event.set()
                discard = True
            else:
                self.state = DispatchState.COMMITTING
                committed = prepared.state_change.coordinator.commit_prepared(
                    prepared.state_change.base_state,
                    prepared.state_change.next_state,
                )
                self.result = prepared.result if committed else prepared.conflict_result
                self.encoded_line = (
                    prepared.encoded_line if committed else prepared.conflict_encoded_line
                )
                self.state = DispatchState.COMPLETED
                self.history.append(self.state)
                self.event.set()
                discard = not committed
        if committed:
            prepared.state_change.release_after_commit()
        elif discard:
            prepared.state_change.discard()
        return committed

    def fail(self, error: ErrorDetails) -> bool:
        with self._lock:
            if self._is_terminal_locked():
                return False
            self.state = DispatchState.FAILED
            self.error = error
            self.history.append(self.state)
            self.event.set()
            return True

    def cancel_before_execution(self, error: ErrorDetails) -> bool:
        with self._lock:
            if self._is_terminal_locked():
                return False
            self.state = DispatchState.CANCELLED_BEFORE_EXECUTION
            self.error = error
            self.history.append(self.state)
            self.event.set()
            return True

    def time_out_before_execution(self, error: ErrorDetails) -> bool:
        with self._lock:
            if self._is_terminal_locked():
                return False
            self.state = DispatchState.TIMED_OUT_BEFORE_EXECUTION
            self.error = error
            self.history.append(self.state)
            self.event.set()
            return True

    def abandon_result(self, error: ErrorDetails) -> bool:
        with self._lock:
            if self._is_terminal_locked():
                return False
            self.state = DispatchState.RESULT_ABANDONED
            self.error = error
            self.history.append(self.state)
            self.event.set()
            return True

    def cancel_or_abandon(self, cancel_error: ErrorDetails, abandon_error: ErrorDetails) -> bool:
        observation = self.cancel_or_observe(cancel_error, abandon_error)
        return observation.state in {
            DispatchState.CANCELLED_BEFORE_EXECUTION,
            DispatchState.RESULT_ABANDONED,
        }

    def cancel_or_observe(
        self,
        cancel_error: ErrorDetails,
        abandon_error: ErrorDetails,
    ) -> _CompletionObservation:
        with self._lock:
            if self._is_terminal_locked():
                return self._observation_locked()
            if self.state == DispatchState.EXECUTING:
                self.state = DispatchState.RESULT_ABANDONED
                self.error = abandon_error
            else:
                self.state = DispatchState.CANCELLED_BEFORE_EXECUTION
                self.error = cancel_error
            self.history.append(self.state)
            self.event.set()
            return self._observation_locked()

    def expire_or_observe(self, timeout_error: ErrorDetails) -> _CompletionObservation:
        with self._lock:
            if self._is_terminal_locked():
                return self._observation_locked()
            if self.state == DispatchState.EXECUTING:
                self.state = DispatchState.RESULT_ABANDONED
            else:
                self.state = DispatchState.TIMED_OUT_BEFORE_EXECUTION
            self.error = timeout_error
            self.history.append(self.state)
            self.event.set()
            return self._observation_locked()

    def observe(self) -> _CompletionObservation:
        with self._lock:
            return self._observation_locked()

    def _observation_locked(self) -> _CompletionObservation:
        return _CompletionObservation(
            result=self.result,
            encoded_line=self.encoded_line,
            error=self.error,
            state=self.state,
        )

    def _is_terminal_locked(self) -> bool:
        return self.state in {
            DispatchState.COMPLETED,
            DispatchState.FAILED,
            DispatchState.CANCELLED_BEFORE_EXECUTION,
            DispatchState.TIMED_OUT_BEFORE_EXECUTION,
            DispatchState.RESULT_ABANDONED,
        }


class MainThreadDispatcher:
    """Bounded dispatcher that wakes a FreeCAD GUI-thread QObject slot."""

    def __init__(
        self,
        *,
        queue_capacity: int = DEFAULT_DISPATCH_QUEUE_CAPACITY,
        operations: dict[str, DispatchOperation] | None = None,
    ) -> None:
        if queue_capacity <= 0:
            raise ValueError("dispatcher queue capacity must be positive")
        self._queue_capacity = queue_capacity
        self._generation_id = str(uuid.uuid4())
        self._queue: deque[_QueuedRequest] = deque()
        self._pending: dict[str, _DispatchCompletion] = {}
        self._lock = threading.Lock()
        self._lifecycle_state = DispatcherLifecycleState.CREATED
        self._runtime: DispatcherRuntime | None = None
        self._operations: dict[str, DispatchOperation] = {
            DISPATCHER_PROBE_METHOD: self._run_dispatcher_probe,
        }
        if operations:
            self._operations.update(operations)

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._lifecycle_state == DispatcherLifecycleState.RUNNING

    @property
    def generation_id(self) -> str:
        return self._generation_id

    @property
    def queued_count(self) -> int:
        with self._lock:
            return len(self._queue)

    @property
    def pending_count(self) -> int:
        with self._lock:
            return len(self._pending)

    def attach_runtime(self, runtime: DispatcherRuntime) -> None:
        with self._lock:
            if self._lifecycle_state != DispatcherLifecycleState.CREATED:
                raise RuntimeError("dispatcher runtime cannot change while running")
            self._runtime = runtime

    def start(self) -> None:
        with self._lock:
            if self._lifecycle_state == DispatcherLifecycleState.RUNNING:
                return
            if self._lifecycle_state == DispatcherLifecycleState.STOPPED:
                raise RuntimeError("stopped dispatcher instances cannot be restarted")
            if self._lifecycle_state == DispatcherLifecycleState.STOPPING:
                raise RuntimeError("dispatcher is stopping")
            self._lifecycle_state = DispatcherLifecycleState.RUNNING

    def stop(self, timeout_seconds: float = DEFAULT_DISPATCH_SHUTDOWN_TIMEOUT_SECONDS) -> None:
        del timeout_seconds
        runtime: DispatcherRuntime | None
        queued: list[_QueuedRequest]
        pending: list[_DispatchCompletion]
        with self._lock:
            if self._lifecycle_state == DispatcherLifecycleState.STOPPED:
                return
            self._lifecycle_state = DispatcherLifecycleState.STOPPING
            queued = list(self._queue)
            self._queue.clear()
            pending = list(self._pending.values())
            self._pending.clear()
            runtime = self._runtime

        cancel_error = ErrorDetails(
            code=BridgeErrorCode.DISPATCHER_CANCELLED,
            retryable=True,
            message="The dispatcher request was cancelled before execution.",
        )
        abandon_error = ErrorDetails(
            code=BridgeErrorCode.DISPATCHER_RESULT_ABANDONED,
            retryable=True,
            message="The dispatcher request result was abandoned after execution started.",
        )
        for item in queued:
            item.completion.cancel_before_execution(cancel_error)
        for completion in pending:
            completion.cancel_or_abandon(cancel_error, abandon_error)
        if runtime is not None:
            with contextlib.suppress(Exception):
                runtime.close()
        with self._lock:
            self._runtime = None
            self._lifecycle_state = DispatcherLifecycleState.STOPPED

    def submit(
        self,
        *,
        operation: str,
        payload: dict[str, Any],
        request_id: str,
        timeout_seconds: float,
    ) -> dict[str, Any]:
        return self.submit_with_metadata(
            operation=operation,
            payload=payload,
            request_id=request_id,
            timeout_seconds=timeout_seconds,
        ).result

    def submit_with_metadata(
        self,
        *,
        operation: str,
        payload: dict[str, Any],
        request_id: str,
        timeout_seconds: float,
    ) -> DispatchSubmission:
        try:
            _validate_dispatch_payload(operation, payload)
        except ProtocolValidationError as exc:
            raise DispatcherSubmissionError(_invalid_dispatch_params_error()) from exc

        if timeout_seconds <= 0:
            raise DispatcherSubmissionError(_dispatcher_timeout_error())
        if operation not in self._operations:
            raise DispatcherSubmissionError(
                ErrorDetails(
                    code=BridgeErrorCode.UNKNOWN_DISPATCH_OPERATION,
                    retryable=False,
                    message="The dispatcher operation is not registered.",
                )
            )

        deadline = time.monotonic() + timeout_seconds
        dispatch_id = str(uuid.uuid4())
        runtime: DispatcherRuntime | None
        with self._lock:
            runtime = self._runtime
            if self._lifecycle_state in {
                DispatcherLifecycleState.STOPPING,
                DispatcherLifecycleState.STOPPED,
            }:
                raise DispatcherSubmissionError(_freecad_shutting_down_error())
            if runtime is None or self._lifecycle_state != DispatcherLifecycleState.RUNNING:
                raise DispatcherSubmissionError(_dispatcher_unavailable_error())
            if len(self._queue) >= self._queue_capacity:
                raise DispatcherSubmissionError(
                    ErrorDetails(
                        code=BridgeErrorCode.DISPATCHER_QUEUE_FULL,
                        retryable=True,
                        message="The FreeCAD GUI dispatcher queue is full.",
                    )
                )

            completion = _DispatchCompletion()
            request = DispatchRequest(
                request_id=request_id,
                dispatch_id=dispatch_id,
                generation_id=self._generation_id,
                operation=operation,
                payload=dict(payload),
                caller_was_gui_thread=runtime.is_gui_thread(),
                deadline=deadline,
            )
            self._pending[dispatch_id] = completion
            self._queue.append(_QueuedRequest(request=request, completion=completion))

        try:
            runtime.emit()
        except Exception as exc:
            completion.fail(
                ErrorDetails(
                    code=BridgeErrorCode.DISPATCHER_UNAVAILABLE,
                    retryable=True,
                    message="The FreeCAD GUI dispatcher could not be notified.",
                )
            )
            self._remove_pending(dispatch_id)
            raise DispatcherSubmissionError(
                completion.error or _dispatcher_unavailable_error(),
                dispatch_id=dispatch_id,
                states=completion.states,
            ) from exc

        remaining = max(0.0, deadline - time.monotonic())
        signalled = completion.event.wait(remaining)
        observation = (
            completion.observe()
            if signalled
            else completion.expire_or_observe(_dispatcher_timeout_error())
        )
        self._remove_pending(dispatch_id)
        if observation.result is not None and observation.state == DispatchState.COMPLETED:
            return DispatchSubmission(
                result=observation.result,
                encoded_line=observation.encoded_line,
            )
        raise DispatcherSubmissionError(
            observation.error or _dispatcher_unavailable_error(),
            dispatch_id=dispatch_id,
            states=completion.states,
        )

    def _drain_queued(self) -> None:
        while True:
            with self._lock:
                if not self._queue:
                    return
                item = self._queue.popleft()

            request = item.request
            completion = item.completion
            if request.generation_id != self._generation_id:
                completion.abandon_result(_result_abandoned_error())
                self._remove_pending(request.dispatch_id)
                continue
            if completion.is_terminal():
                self._remove_pending(request.dispatch_id)
                continue
            if time.monotonic() >= request.deadline:
                completion.time_out_before_execution(_dispatcher_timeout_error())
                self._remove_pending(request.dispatch_id)
                continue
            if not completion.begin_executing():
                self._remove_pending(request.dispatch_id)
                continue

            operation = self._operations.get(request.operation)
            if operation is None:
                completion.fail(
                    ErrorDetails(
                        code=BridgeErrorCode.UNKNOWN_DISPATCH_OPERATION,
                        retryable=False,
                        message="The dispatcher operation is not registered.",
                    )
                )
                self._remove_pending(request.dispatch_id)
                continue

            try:
                result = operation(request)
                if isinstance(result, PreparedDispatchResult):
                    completion.complete_prepared(
                        result,
                        request,
                        self._generation_id,
                    )
                elif isinstance(result, dict):
                    completion.complete(result)
                else:
                    raise TypeError("dispatcher operation returned non-object")
            except Exception:
                completion.fail(
                    ErrorDetails(
                        code=BridgeErrorCode.GUI_THREAD_EXECUTION_FAILED,
                        retryable=False,
                        message="The FreeCAD GUI dispatcher operation failed.",
                    )
                )
            finally:
                self._remove_pending(request.dispatch_id)

    def _run_dispatcher_probe(self, request: DispatchRequest) -> dict[str, Any]:
        DispatcherProbeRequest.model_validate(request.payload)
        runtime = self._runtime
        metadata = (
            runtime.metadata()
            if runtime is not None
            else DispatcherRuntimeMetadata(
                freecad_version="unavailable",
                python_version=platform.python_version(),
                pyside_version="unavailable",
                qt_version="unavailable",
            )
        )
        result = DispatcherProbeResult(
            request_id=request.request_id,
            dispatcher_status="ready",
            executed_on_gui_thread=bool(runtime and runtime.is_gui_thread()),
            caller_was_gui_thread=request.caller_was_gui_thread,
            dispatcher_protocol_version=DISPATCHER_PROTOCOL_VERSION,
            freecad_version=metadata.freecad_version,
            python_version=metadata.python_version,
            pyside_version=metadata.pyside_version,
            qt_version=metadata.qt_version,
        )
        return result.model_dump(mode="json")

    def _remove_pending(self, dispatch_id: str) -> None:
        with self._lock:
            self._pending.pop(dispatch_id, None)


def create_qt_dispatcher(
    *,
    queue_capacity: int = DEFAULT_DISPATCH_QUEUE_CAPACITY,
    operations: dict[str, DispatchOperation] | None = None,
) -> MainThreadDispatcher:
    """Create a dispatcher backed by a PySide queued signal on the GUI thread."""

    import FreeCAD  # type: ignore
    import PySide  # type: ignore
    from PySide import QtCore, QtWidgets  # type: ignore

    app = QtWidgets.QApplication.instance()
    if app is None:
        raise RuntimeError("QApplication is unavailable")
    gui_thread = app.thread()
    if QtCore.QThread.currentThread() != gui_thread:
        raise RuntimeError("dispatcher must be created on the FreeCAD GUI thread")

    dispatcher = MainThreadDispatcher(
        queue_capacity=queue_capacity,
        operations=operations,
    )

    class _DispatchObject(QtCore.QObject):  # type: ignore[misc]
        wake = QtCore.Signal()

        def __init__(self) -> None:
            super().__init__()
            self.wake.connect(self._on_wake, QtCore.Qt.QueuedConnection)

        @QtCore.Slot()
        def _on_wake(self) -> None:
            dispatcher._drain_queued()

    dispatch_object = _DispatchObject()
    if dispatch_object.thread() != gui_thread:
        raise RuntimeError("dispatcher QObject was not created on the FreeCAD GUI thread")

    def metadata() -> DispatcherRuntimeMetadata:
        return DispatcherRuntimeMetadata(
            freecad_version=_safe_freecad_version(FreeCAD),
            python_version=platform.python_version(),
            pyside_version=str(getattr(PySide, "__version__", "unavailable")),
            qt_version=_safe_qt_version(QtCore),
        )

    runtime = DispatcherRuntime(
        emit=dispatch_object.wake.emit,
        is_gui_thread=lambda: QtCore.QThread.currentThread() == gui_thread,
        metadata=metadata,
        close=lambda: _close_dispatch_object(dispatch_object, dispatch_object._on_wake),
        owner=dispatch_object,
    )
    dispatcher.attach_runtime(runtime)
    dispatcher.start()
    return dispatcher


def _close_dispatch_object(dispatch_object: Any, callback: Callable[[], None]) -> None:
    with contextlib.suppress(Exception):
        dispatch_object.wake.disconnect(callback)
    with contextlib.suppress(Exception):
        dispatch_object.deleteLater()


def _safe_freecad_version(freecad_module: Any) -> str:
    try:
        version = freecad_module.Version()
    except Exception:
        return "unavailable"
    if not isinstance(version, list | tuple) or len(version) < 3:
        return "unavailable"
    return ".".join(str(part) for part in version[:3])[:64] or "unavailable"


def _safe_qt_version(qt_core: Any) -> str:
    q_version = getattr(qt_core, "qVersion", None)
    if callable(q_version):
        with contextlib.suppress(Exception):
            value = str(q_version())
            return value[:64] if value else "unavailable"
    return str(getattr(qt_core, "__version__", "unavailable"))[:64] or "unavailable"


def _dispatcher_unavailable_error() -> ErrorDetails:
    return ErrorDetails(
        code=BridgeErrorCode.DISPATCHER_UNAVAILABLE,
        retryable=True,
        message="The FreeCAD GUI dispatcher is unavailable.",
    )


def _dispatcher_timeout_error() -> ErrorDetails:
    return ErrorDetails(
        code=BridgeErrorCode.DISPATCHER_TIMEOUT,
        retryable=True,
        message="The FreeCAD GUI dispatcher request timed out before completion.",
    )


def _invalid_dispatch_params_error() -> ErrorDetails:
    return ErrorDetails(
        code=BridgeErrorCode.INVALID_DISPATCH_PARAMS,
        retryable=False,
        message="Dispatcher request parameters are invalid.",
    )


def _result_abandoned_error() -> ErrorDetails:
    return ErrorDetails(
        code=BridgeErrorCode.DISPATCHER_RESULT_ABANDONED,
        retryable=True,
        message="The dispatcher request result was abandoned after execution started.",
    )


def _freecad_shutting_down_error() -> ErrorDetails:
    return ErrorDetails(
        code=BridgeErrorCode.FREECAD_SHUTTING_DOWN,
        retryable=True,
        message="FreeCAD is shutting down.",
    )


def _validate_dispatch_payload(operation: str, payload: dict[str, Any]) -> None:
    if operation == DISPATCHER_PROBE_METHOD:
        DispatcherProbeRequest.model_validate(payload)
    elif operation == DOCUMENT_GET_ACTIVE_METHOD:
        DocumentGetActiveRequest.model_validate(payload)
    elif operation == DOCUMENT_LIST_OBJECTS_METHOD:
        DocumentListObjectsRequest.model_validate(payload)
    elif operation == DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD:
        DocumentGetDependencyGraphRequest.model_validate(payload)
