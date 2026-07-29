from __future__ import annotations

import json
import queue
import socket
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any, TypeVar, cast

from opencad_protocol.dependency_graph import DependencyGraphSummary, DependencyNode
from opencad_protocol.dependency_inspection import (
    DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD,
)
from opencad_protocol.envelope import ResponseEnvelope
from opencad_protocol.errors import BridgeErrorCode
from opencad_protocol.handshake import BridgeHandshakeResult
from opencad_protocol.identity import (
    DocumentSessionId,
    InspectionSnapshotId,
    ObjectSessionId,
)
from opencad_protocol.inspection import PageMetadata, TruncationMetadata
from opencad_protocol.inspection_errors import (
    InspectionErrorCode,
    InspectionResultEnvelope,
    inspection_error,
)
from opencad_protocol.security import MAX_PAYLOAD_BYTES
from opencad_protocol.version import BRIDGE_VERSION, PROTOCOL_VERSION
from OpenCADBridge.bridge_server import (
    BridgeServerConfig,
    OpenCADBridgeServer,
    _BridgeRequestHandler,
)
from OpenCADBridge.dependency_graph_adapter import (
    create_document_get_dependency_graph_operation,
)
from OpenCADBridge.document_lifecycle import DocumentLifecycleTracker
from OpenCADBridge.gui_dispatcher import (
    DispatcherRuntime,
    DispatcherRuntimeMetadata,
    DispatchOperation,
    MainThreadDispatcher,
)
from OpenCADBridge.identity_session import IdentitySession
from OpenCADBridge.response_encoding import encode_response_line

TOKEN = "dependency-graph-test-token"
_T = TypeVar("_T")


class _GuiRuntime:
    def __init__(self) -> None:
        self.tasks: queue.Queue[Callable[[], None] | None] = queue.Queue()
        self.ready = threading.Event()
        self.thread_id: int | None = None
        self.emit_count = 0
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        assert self.ready.wait(1)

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

        self.tasks.put(task)
        assert done.wait(2)
        if "error" in holder:
            raise cast(BaseException, holder["error"])
        return cast(_T, holder["result"])

    def close(self) -> None:
        if self.thread.is_alive():
            self.tasks.put(None)
            self.thread.join(timeout=1)

    def _emit(self, dispatcher: MainThreadDispatcher) -> None:
        self.emit_count += 1
        self.tasks.put(dispatcher._drain_queued)

    def _run(self) -> None:
        self.thread_id = threading.get_ident()
        self.ready.set()
        while True:
            task = self.tasks.get()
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


class _Object:
    def __init__(self, document: _Document, name: str) -> None:
        self.Document = document
        self.Name = name
        self.Label = name
        self.TypeId = "Part::Feature"
        self.OutList: list[_Object] = []

    @property
    def InList(self) -> Any:  # noqa: N802
        raise AssertionError("InList must not be read")


class _Document:
    def __init__(self) -> None:
        self.Name = "Unnamed"
        self.Label = "Bridge dependency fixture"
        self.Objects: list[_Object] = []

    def isModified(self) -> bool:  # noqa: N802
        return False

    def getObject(self, name: str) -> _Object | None:  # noqa: N802
        return next((item for item in self.Objects if item.Name == name), None)


class _FreeCAD:
    def __init__(self, document: _Document | None) -> None:
        self.document = document

    def activeDocument(self) -> _Document | None:  # noqa: N802
        return self.document

    def listDocuments(self) -> dict[str, _Document]:  # noqa: N802
        return {"Unnamed": self.document} if self.document is not None else {}


def _metadata() -> BridgeHandshakeResult:
    return BridgeHandshakeResult(
        protocol_version=PROTOCOL_VERSION,
        bridge_version=BRIDGE_VERSION,
        freecad_version="1.1.1",
        python_version="3.11.14",
        occt_version="7.8.1",
        session_id="dependency-session",
        capabilities=("health", "document_read"),
    )


@contextmanager
def _running_bridge(
    operation: DispatchOperation,
    runtime: _GuiRuntime,
) -> Iterator[tuple[OpenCADBridgeServer, MainThreadDispatcher]]:
    dispatcher = MainThreadDispatcher(operations={DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD: operation})
    dispatcher.attach_runtime(runtime.runtime(dispatcher))
    dispatcher.start()
    server = OpenCADBridgeServer(
        BridgeServerConfig(port=0, session_token=TOKEN),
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
    request_id: str = "dependency-request",
    params: object = None,
    include_params: bool = True,
) -> dict[str, object]:
    payload: dict[str, object] = {
        "protocol_version": PROTOCOL_VERSION,
        "request_id": request_id,
        "session_token": TOKEN,
        "method": DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD,
    }
    if include_params:
        payload["params"] = {} if params is None else params
    return payload


def _raw_rpc(port: int, payload: dict[str, object]) -> tuple[dict[str, Any], bytes]:
    with socket.create_connection(("127.0.0.1", port), timeout=1) as connection:
        connection.settimeout(2)
        connection.sendall(json.dumps(payload).encode() + b"\n")
        raw = connection.recv(MAX_PAYLOAD_BYTES + 1)
    return json.loads(raw.partition(b"\n")[0]), raw


def _operation(
    runtime: _GuiRuntime,
    freecad: _FreeCAD,
) -> tuple[IdentitySession, DispatchOperation]:
    def create() -> tuple[IdentitySession, DocumentLifecycleTracker]:
        tracker = DocumentLifecycleTracker()
        tracker.activate(object_backed=True)
        return (
            IdentitySession(
                lifecycle_tracker=tracker,
                random_bytes=_ByteSource(),
            ),
            tracker,
        )

    session, tracker = runtime.call(create)
    return (
        session,
        create_document_get_dependency_graph_operation(freecad, session, tracker),
    )


def test_authenticated_graph_success_uses_top_level_domain_envelope() -> None:
    runtime = _GuiRuntime()
    document = _Document()
    dependency = _Object(document, "Sketch")
    dependent = _Object(document, "Pad")
    dependent.OutList = [dependency]
    document.Objects = [dependency, dependent]
    session, operation = _operation(runtime, _FreeCAD(document))

    with _running_bridge(operation, runtime) as (server, _dispatcher):
        wire, raw = _raw_rpc(server.port, _request(request_id="dependency-success"))

    envelope = InspectionResultEnvelope.model_validate(wire)
    graph = DependencyGraphSummary.model_validate(envelope.result)
    assert envelope.ok
    assert len(graph.nodes) == 2
    assert len(graph.edges) == 1
    assert session.object_entry_count == 2
    assert raw == encode_response_line(envelope)
    assert len(raw) <= MAX_PAYLOAD_BYTES


def test_no_active_document_is_graph_domain_error() -> None:
    runtime = _GuiRuntime()
    _session, operation = _operation(runtime, _FreeCAD(None))

    with _running_bridge(operation, runtime) as (server, _dispatcher):
        wire, _raw = _raw_rpc(server.port, _request())

    envelope = InspectionResultEnvelope.model_validate(wire)
    assert envelope.error is not None
    assert envelope.error.code == InspectionErrorCode.NO_ACTIVE_DOCUMENT


def test_invalid_and_omitted_params_have_zero_dispatch_and_identity_effects() -> None:
    runtime = _GuiRuntime()
    document = _Document()
    session, operation = _operation(runtime, _FreeCAD(document))
    before = session.issued_id_count
    invalid_payloads = [
        _request(params={"cursor": "x"}),
        _request(params=[]),
        _request(params="bad"),
        _request(include_params=False),
    ]
    null_payload = _request()
    null_payload["params"] = None
    invalid_payloads.append(null_payload)

    with _running_bridge(operation, runtime) as (server, dispatcher):
        wires = [_raw_rpc(server.port, payload)[0] for payload in invalid_payloads]
        assert dispatcher.queued_count == 0
        assert dispatcher.pending_count == 0

    for wire in wires:
        response = ResponseEnvelope.model_validate(wire)
        assert response.error is not None
        assert response.error.code == BridgeErrorCode.INVALID_DISPATCH_PARAMS
    assert runtime.emit_count == 0
    assert session.issued_id_count == before


def test_schema_invalid_graph_operation_result_is_sanitized() -> None:
    runtime = _GuiRuntime()

    def operation(_request: object) -> dict[str, Any]:
        return {"private": "bad"}

    with _running_bridge(operation, runtime) as (server, _dispatcher):
        wire, _raw = _raw_rpc(server.port, _request())

    envelope = InspectionResultEnvelope.model_validate(wire)
    assert envelope.error is not None
    assert envelope.error.code == InspectionErrorCode.FREECAD_INSPECTION_FAILED
    assert envelope.error.message_code == "schema_validation_failed"


class _RecordingSocket:
    def __init__(self) -> None:
        self.calls: list[bytes] = []

    def sendall(self, data: bytes) -> None:
        self.calls.append(data)


def _exact_limit_graph_envelope() -> InspectionResultEnvelope:
    document_id = DocumentSessionId("doc_" + ("A" * 22))
    snapshot_id = InspectionSnapshotId("snap_" + ("B" * 22))
    for count in range(1, 501):
        nodes = [
            DependencyNode(
                object_id=ObjectSessionId(f"obj_{index:022d}"),
                document_id=document_id,
                label="L",
                type_id="X",
            )
            for index in range(count)
        ]
        graph = DependencyGraphSummary(
            document_id=document_id,
            snapshot_id=snapshot_id,
            nodes=tuple(nodes),
            edges=(),
            page=PageMetadata(limit=500, returned_count=count),
            truncation=TruncationMetadata(truncated=False),
        )
        envelope = InspectionResultEnvelope(
            request_id="r",
            ok=True,
            result=graph.model_dump(mode="json"),
            error=None,
        )
        base_size = len(encode_response_line(envelope))
        available_growth = count * 255
        if not (base_size <= MAX_PAYLOAD_BYTES <= base_size + available_growth):
            continue
        remaining = MAX_PAYLOAD_BYTES - base_size
        exact_nodes: list[DependencyNode] = []
        for node in nodes:
            growth = min(255, remaining)
            exact_nodes.append(
                DependencyNode(
                    object_id=node.object_id,
                    document_id=document_id,
                    label="L" * (growth + 1),
                    type_id=node.type_id,
                )
            )
            remaining -= growth
        exact_graph = DependencyGraphSummary(
            document_id=document_id,
            snapshot_id=snapshot_id,
            nodes=tuple(exact_nodes),
            edges=(),
            page=PageMetadata(limit=500, returned_count=count),
            truncation=TruncationMetadata(truncated=False),
        )
        exact = InspectionResultEnvelope(
            request_id="r",
            ok=True,
            result=exact_graph.model_dump(mode="json"),
            error=None,
        )
        if len(encode_response_line(exact)) == MAX_PAYLOAD_BYTES:
            return exact
    raise AssertionError("could not construct exact dependency response boundary")


def test_graph_writer_rejects_prepared_byte_mismatch_without_writing() -> None:
    response = InspectionResultEnvelope(
        request_id="dependency-mismatch",
        ok=False,
        result=None,
        error=inspection_error(
            InspectionErrorCode.FREECAD_INSPECTION_FAILED,
            "schema_validation_failed",
        ),
    )
    recording_socket = _RecordingSocket()
    handler = object.__new__(_BridgeRequestHandler)
    handler.request = recording_socket

    handler._write_response(response, prepared_line=b"not-the-canonical-line\n")

    assert recording_socket.calls == []


def test_graph_writer_sends_65536_once_and_65537_zero_times() -> None:
    exact = _exact_limit_graph_envelope()
    exact_line = encode_response_line(exact)
    exact_socket = _RecordingSocket()
    exact_handler = object.__new__(_BridgeRequestHandler)
    exact_handler.request = exact_socket

    exact_handler._write_response(exact, prepared_line=exact_line)

    assert len(exact_line) == 65_536
    assert exact_socket.calls == [exact_line]

    oversize = InspectionResultEnvelope(
        request_id="rr",
        ok=True,
        result=exact.result,
        error=None,
    )
    oversize_line = encode_response_line(oversize)
    oversize_socket = _RecordingSocket()
    oversize_handler = object.__new__(_BridgeRequestHandler)
    oversize_handler.request = oversize_socket

    oversize_handler._write_response(oversize, prepared_line=oversize_line)

    assert len(oversize_line) == 65_537
    assert oversize_socket.calls == []
