from __future__ import annotations

import json
import queue
import socket
import threading
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from typing import Any, TypeVar, cast

from opencad_protocol.document import DOCUMENT_GET_ACTIVE_METHOD
from opencad_protocol.envelope import ResponseEnvelope
from opencad_protocol.errors import BridgeErrorCode
from opencad_protocol.handshake import BridgeHandshakeResult
from opencad_protocol.inspection import DocumentSummary
from opencad_protocol.inspection_errors import InspectionErrorCode, InspectionResultEnvelope
from opencad_protocol.version import BRIDGE_VERSION, PROTOCOL_VERSION
from OpenCADBridge.bridge_server import BridgeServerConfig, OpenCADBridgeServer
from OpenCADBridge.document_lifecycle import DocumentLifecycleTracker
from OpenCADBridge.gui_dispatcher import (
    DispatcherRuntime,
    DispatcherRuntimeMetadata,
    DispatchOperation,
    MainThreadDispatcher,
)
from OpenCADBridge.identity_session import IdentitySession
from OpenCADBridge.readonly_adapter import create_document_get_active_operation

TOKEN = "document-test-token"
_T = TypeVar("_T")


class _GuiRuntime:
    def __init__(self) -> None:
        self._tasks: queue.Queue[Callable[[], None] | None] = queue.Queue()
        self._ready = threading.Event()
        self.thread_id: int | None = None
        self.emit_count = 0
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        assert self._ready.wait(1)

    def runtime(self, dispatcher: MainThreadDispatcher) -> DispatcherRuntime:
        return DispatcherRuntime(
            emit=lambda: self._emit(dispatcher),
            is_gui_thread=lambda: threading.get_ident() == self.thread_id,
            metadata=lambda: DispatcherRuntimeMetadata(
                freecad_version="1.1.1",
                python_version="3.11.14",
                pyside_version="6.8.3",
                qt_version="6.8.3",
            ),
            close=self.close,
        )

    def call(self, callback: Callable[[], _T]) -> _T:
        done = threading.Event()
        holder: dict[str, Any] = {}

        def task() -> None:
            try:
                holder["result"] = callback()
            except BaseException as exc:
                holder["error"] = exc
            finally:
                done.set()

        self._tasks.put(task)
        assert done.wait(1)
        if "error" in holder:
            raise cast(BaseException, holder["error"])
        return cast(_T, holder["result"])

    def close(self) -> None:
        if not self.thread.is_alive():
            return
        self._tasks.put(None)
        self.thread.join(timeout=1)

    def _emit(self, dispatcher: MainThreadDispatcher) -> None:
        self.emit_count += 1
        self._tasks.put(dispatcher._drain_queued)

    def _run(self) -> None:
        self.thread_id = threading.get_ident()
        self._ready.set()
        while True:
            task = self._tasks.get()
            if task is None:
                return
            task()


class _ByteSource:
    def __init__(self) -> None:
        self.value = 1

    def __call__(self, size: int) -> bytes:
        value = self.value
        self.value += 1
        return value.to_bytes(size, "big")


class _Objects:
    def __init__(self, count: int) -> None:
        self.count = count

    def __len__(self) -> int:
        return self.count

    def __iter__(self) -> Iterator[object]:
        raise AssertionError("objects must not be iterated")


class _Document:
    def __init__(self, label: str = "Bridge document", count: int = 1) -> None:
        self.Name = "Unnamed"
        self.Label = label
        self.Objects = _Objects(count)

    def isModified(self) -> bool:  # noqa: N802 - FreeCAD API name.
        return False


class _FakeFreeCAD:
    def __init__(self, sequence: list[_Document | None], live: list[_Document]) -> None:
        self.sequence = sequence
        self.live = live
        self.index = 0
        self.active_calls = 0

    def activeDocument(self) -> _Document | None:  # noqa: N802 - FreeCAD API name.
        self.active_calls += 1
        index = min(self.index, len(self.sequence) - 1)
        self.index += 1
        return self.sequence[index]

    def listDocuments(self) -> dict[str, _Document]:  # noqa: N802 - FreeCAD API name.
        return {f"Doc{index}": document for index, document in enumerate(self.live)}


def _metadata() -> BridgeHandshakeResult:
    return BridgeHandshakeResult(
        protocol_version=PROTOCOL_VERSION,
        bridge_version=BRIDGE_VERSION,
        freecad_version="1.1.1",
        python_version="3.11.14",
        occt_version="7.8.1",
        session_id="document-session",
        capabilities=("health", "document_read"),
    )


@contextmanager
def _running_bridge(
    operation: DispatchOperation,
    runtime: _GuiRuntime,
    *,
    timeout_seconds: float = 1.0,
) -> Iterator[tuple[OpenCADBridgeServer, MainThreadDispatcher]]:
    dispatcher = MainThreadDispatcher(
        operations={DOCUMENT_GET_ACTIVE_METHOD: operation},
    )
    dispatcher.attach_runtime(runtime.runtime(dispatcher))
    dispatcher.start()
    server = OpenCADBridgeServer(
        BridgeServerConfig(
            port=0,
            session_token=TOKEN,
            request_timeout_seconds=timeout_seconds,
            max_concurrent_clients=32,
        ),
        runtime_snapshot=_metadata(),
        dispatcher=dispatcher,
    )
    server.start()
    try:
        yield server, dispatcher
    finally:
        server.stop()
        dispatcher.stop()


def _request(
    *,
    params: object = None,
    request_id: str = "document-request",
    token: str = TOKEN,
) -> dict[str, object]:
    return {
        "protocol_version": PROTOCOL_VERSION,
        "request_id": request_id,
        "session_token": token,
        "method": DOCUMENT_GET_ACTIVE_METHOD,
        "params": {} if params is None else params,
    }


def _raw_rpc(port: int, payload: dict[str, object] | bytes) -> dict[str, Any]:
    data = payload if isinstance(payload, bytes) else json.dumps(payload).encode() + b"\n"
    with socket.create_connection(("127.0.0.1", port), timeout=1) as connection:
        connection.settimeout(2)
        connection.sendall(data)
        raw = connection.recv(65_536)
    return json.loads(raw.partition(b"\n")[0])


def _real_operation(
    runtime: _GuiRuntime,
    freecad: _FakeFreeCAD,
) -> tuple[IdentitySession, DispatchOperation]:
    def create_session() -> IdentitySession:
        tracker = DocumentLifecycleTracker()
        tracker.activate()
        return IdentitySession(
            lifecycle_tracker=tracker,
            random_bytes=_ByteSource(),
        )

    session = runtime.call(create_session)
    return session, create_document_get_active_operation(freecad, session)


def test_authenticated_document_get_active_success_is_top_level_domain_envelope() -> None:
    runtime = _GuiRuntime()
    document = _Document()
    session, operation = _real_operation(runtime, _FakeFreeCAD([document], [document]))

    with _running_bridge(operation, runtime) as (server, _dispatcher):
        wire = _raw_rpc(server.port, _request(request_id="success-request"))

    response = InspectionResultEnvelope.model_validate(wire)
    assert response.request_id == "success-request"
    assert response.ok is True
    assert response.result is not None
    summary = DocumentSummary.model_validate(response.result)
    assert summary.object_count == 1
    assert summary.identity_session_id == session.identity_session_id
    serialized = json.dumps(wire).lower()
    assert "lifecycle" not in serialized
    assert "epoch" not in serialized
    assert "tombstone" not in serialized


def test_no_active_document_and_document_closed_are_domain_errors() -> None:
    runtime = _GuiRuntime()
    no_active_session, no_active_operation = _real_operation(
        runtime,
        _FakeFreeCAD([None], []),
    )
    with _running_bridge(no_active_operation, runtime) as (server, _dispatcher):
        no_active_wire = _raw_rpc(server.port, _request(request_id="no-active"))
    no_active = InspectionResultEnvelope.model_validate(no_active_wire)
    assert no_active.error is not None
    assert no_active.error.code == InspectionErrorCode.NO_ACTIVE_DOCUMENT
    assert no_active_session.issued_id_count == 1

    runtime = _GuiRuntime()
    document = _Document()
    closed_session, closed_operation = _real_operation(
        runtime,
        _FakeFreeCAD([document, None, None], []),
    )
    with _running_bridge(closed_operation, runtime) as (server, _dispatcher):
        closed_wire = _raw_rpc(server.port, _request(request_id="closed"))
    closed = InspectionResultEnvelope.model_validate(closed_wire)
    assert closed.error is not None
    assert closed.error.code == InspectionErrorCode.DOCUMENT_CLOSED
    assert closed_session.issued_id_count == 1


def test_invalid_params_never_queue_emit_read_identity_or_mint_ids() -> None:
    runtime = _GuiRuntime()
    document = _Document()
    freecad = _FakeFreeCAD([document], [document])
    session, operation = _real_operation(runtime, freecad)
    initial_id_count = session.issued_id_count

    with _running_bridge(operation, runtime) as (server, dispatcher):
        wires = [
            _raw_rpc(
                server.port,
                {
                    **_request(request_id=f"invalid-{index}"),
                    "params": params,
                },
            )
            for index, params in enumerate((None, [], "document", 1, False, {"unexpected": True}))
        ]
        assert dispatcher.queued_count == 0
        assert dispatcher.pending_count == 0

    for index, wire in enumerate(wires):
        response = ResponseEnvelope.model_validate(wire)
        assert response.request_id == f"invalid-{index}"
        assert response.error is not None
        assert response.error.code == BridgeErrorCode.INVALID_DISPATCH_PARAMS
        assert response.error.retryable is False
    assert runtime.emit_count == 0
    assert freecad.active_calls == 0
    assert session.issued_id_count == initial_id_count


def test_omitted_params_is_rejected_before_dispatch_or_identity_access() -> None:
    runtime = _GuiRuntime()
    document = _Document()
    freecad = _FakeFreeCAD([document], [document])
    session, operation = _real_operation(runtime, freecad)
    initial_id_count = session.issued_id_count
    request = _request(request_id="omitted-params")
    request.pop("params")

    with _running_bridge(operation, runtime) as (server, dispatcher):
        wire = _raw_rpc(server.port, request)
        assert dispatcher.queued_count == 0
        assert dispatcher.pending_count == 0

    response = ResponseEnvelope.model_validate(wire)
    assert response.request_id == "omitted-params"
    assert response.error is not None
    assert response.error.code == BridgeErrorCode.INVALID_DISPATCH_PARAMS
    assert response.error.retryable is False
    assert runtime.emit_count == 0
    assert freecad.active_calls == 0
    assert session.issued_id_count == initial_id_count
    assert session.document_entry_count == 0


def test_malformed_generic_fields_precede_document_param_classification() -> None:
    runtime = _GuiRuntime()
    document = _Document()
    freecad = _FakeFreeCAD([document], [document])
    session, operation = _real_operation(runtime, freecad)
    initial_id_count = session.issued_id_count
    missing_fields = ("protocol_version", "request_id", "session_token", "method")
    param_variants: tuple[object, ...] = (None, {"unexpected": True})

    with _running_bridge(operation, runtime) as (server, dispatcher):
        wires: list[dict[str, Any]] = []
        for missing_field in missing_fields:
            omitted = _request(request_id=f"missing-{missing_field}-omitted")
            omitted.pop(missing_field)
            omitted.pop("params")
            wires.append(_raw_rpc(server.port, omitted))
            for index, params in enumerate(param_variants):
                malformed = _request(
                    request_id=f"missing-{missing_field}-{index}",
                )
                malformed.pop(missing_field)
                malformed["params"] = params
                wires.append(_raw_rpc(server.port, malformed))
        assert dispatcher.queued_count == 0
        assert dispatcher.pending_count == 0

    for wire in wires:
        response = ResponseEnvelope.model_validate(wire)
        assert response.request_id == "unknown"
        assert response.error is not None
        assert response.error.code == BridgeErrorCode.INVALID_REQUEST
    assert runtime.emit_count == 0
    assert freecad.active_calls == 0
    assert session.issued_id_count == initial_id_count
    assert session.document_entry_count == 0


def test_authentication_precedes_missing_document_params() -> None:
    runtime = _GuiRuntime()
    document = _Document()
    session, operation = _real_operation(runtime, _FakeFreeCAD([document], [document]))
    request = _request(token="wrong-token")
    request.pop("params")

    with _running_bridge(operation, runtime) as (server, _dispatcher):
        wire = _raw_rpc(server.port, request)

    response = ResponseEnvelope.model_validate(wire)
    assert response.error is not None
    assert response.error.code == BridgeErrorCode.AUTHENTICATION_FAILED
    assert runtime.emit_count == 0
    assert session.issued_id_count == 1


def test_authentication_and_malformed_requests_remain_bridge_errors() -> None:
    runtime = _GuiRuntime()
    document = _Document()
    _session, operation = _real_operation(runtime, _FakeFreeCAD([document], [document]))

    with _running_bridge(operation, runtime) as (server, _dispatcher):
        auth_wire = _raw_rpc(server.port, _request(token="wrong-token"))
        malformed_wire = _raw_rpc(server.port, b"not-json\n")
        malformed_shape = _request()
        malformed_shape["params"] = None
        malformed_shape["unexpected"] = True
        malformed_shape_wire = _raw_rpc(server.port, malformed_shape)

    auth = ResponseEnvelope.model_validate(auth_wire)
    malformed = ResponseEnvelope.model_validate(malformed_wire)
    malformed_envelope = ResponseEnvelope.model_validate(malformed_shape_wire)
    assert auth.error is not None
    assert auth.error.code == BridgeErrorCode.AUTHENTICATION_FAILED
    assert malformed.error is not None
    assert malformed.error.code == BridgeErrorCode.INVALID_REQUEST
    assert malformed_envelope.error is not None
    assert malformed_envelope.error.code == BridgeErrorCode.INVALID_REQUEST


def test_malformed_domain_output_fails_closed_as_inspection_error() -> None:
    runtime = _GuiRuntime()

    def malformed_operation(_request: object) -> dict[str, Any]:
        return {
            "schema_version": "document-summary/0.1",
            "unexpected": r"C:\Users\USER\secret.FCStd",
        }

    with _running_bridge(malformed_operation, runtime) as (server, _dispatcher):
        wire = _raw_rpc(server.port, _request())

    response = InspectionResultEnvelope.model_validate(wire)
    assert response.error is not None
    assert response.error.code == InspectionErrorCode.FREECAD_INSPECTION_FAILED
    assert response.error.message_code == "schema_validation_failed"
    assert "users" not in json.dumps(wire).lower()


def test_out_of_scope_inspection_error_is_reclassified_as_schema_failure() -> None:
    runtime = _GuiRuntime()

    def out_of_scope_error(_request: object) -> dict[str, Any]:
        return {
            "schema_version": "inspection-error/0.1",
            "code": "DOCUMENT_NOT_FOUND",
            "retryable": False,
            "message_code": "document_not_found",
        }

    with _running_bridge(out_of_scope_error, runtime) as (server, _dispatcher):
        wire = _raw_rpc(server.port, _request())

    response = InspectionResultEnvelope.model_validate(wire)
    assert response.error is not None
    assert response.error.code == InspectionErrorCode.FREECAD_INSPECTION_FAILED
    assert response.error.message_code == "schema_validation_failed"


def test_dispatcher_timeout_stays_bridge_level_and_late_result_is_abandoned() -> None:
    runtime = _GuiRuntime()
    started = threading.Event()
    release = threading.Event()

    def blocking_operation(_request: object) -> dict[str, Any]:
        started.set()
        assert release.wait(1)
        return {"malformed": True}

    with _running_bridge(
        blocking_operation,
        runtime,
        timeout_seconds=0.05,
    ) as (server, dispatcher):
        holder: dict[str, Any] = {}
        thread = threading.Thread(
            target=lambda: holder.setdefault("wire", _raw_rpc(server.port, _request())),
        )
        thread.start()
        assert started.wait(1)
        thread.join(timeout=1)
        response = ResponseEnvelope.model_validate(holder["wire"])
        assert response.error is not None
        assert response.error.code == BridgeErrorCode.DISPATCHER_TIMEOUT
        release.set()
        runtime.call(lambda: None)
        assert dispatcher.pending_count == 0


def test_concurrent_first_inspections_share_document_id_and_not_snapshots() -> None:
    runtime = _GuiRuntime()
    document = _Document()
    session, operation = _real_operation(runtime, _FakeFreeCAD([document], [document]))

    with _running_bridge(operation, runtime) as (server, _dispatcher):
        with ThreadPoolExecutor(max_workers=8) as executor:
            wires = list(
                executor.map(
                    lambda index: _raw_rpc(
                        server.port,
                        _request(request_id=f"concurrent-{index}"),
                    ),
                    range(16),
                )
            )

    summaries = [
        DocumentSummary.model_validate(InspectionResultEnvelope.model_validate(wire).result)
        for wire in wires
    ]
    assert len({str(summary.document_id) for summary in summaries}) == 1
    assert len({str(summary.snapshot_id) for summary in summaries}) == 16
    assert session.document_entry_count == 1
