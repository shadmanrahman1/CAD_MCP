# Main-thread Dispatcher v0.2.0

## Environment

- FreeCAD: 1.1.1
- Embedded Python: 3.11.14
- OCCT: 7.8.1
- PySide: 6.8.3
- Qt: 6.8.3
- Platform: Windows 11 x86_64

## Architecture Validated

```text
Bridge socket-handler thread
    -> bounded dispatcher
    -> Qt queued signal
    -> QObject slot on FreeCAD GUI thread
    -> structured immutable response
```

## Verified

- Real GUI-thread execution
- Socket caller was not the GUI thread
- Strict `dispatcher.probe` parameters
- `INVALID_DISPATCH_PARAMS` before GUI dispatch
- 100/100 sequential probes
- 100 unique request IDs
- Zero response mismatches
- 16/16 concurrent probes
- Zero cross-delivery
- Bounded queue and lifecycle
- Stop and restart
- Exactly one listener after restart
- Result-abandonment semantics
- No token leakage
- No final process/listener leak
- No document inspection or mutation API exposed

## Evidence

- `tests/evidence/main-thread-dispatcher/environment.json`
- `tests/evidence/main-thread-dispatcher/single-probe.json`
- `tests/evidence/main-thread-dispatcher/invalid-params-summary.json`
- `tests/evidence/main-thread-dispatcher/repeated-100-summary.json`
- `tests/evidence/main-thread-dispatcher/concurrent-burst-summary.json`
- `tests/evidence/main-thread-dispatcher/restart-probe.json`
- `tests/evidence/main-thread-dispatcher/non-mutation-before.json`
- `tests/evidence/main-thread-dispatcher/non-mutation-after.json`
- `tests/evidence/main-thread-dispatcher/manual-test-report.md`

## Non-mutation Evidence

006A does not expose a document-inspection RPC. Non-mutation evidence was
captured by a temporary real-FreeCAD GUI smoke controller that read active
document identity, object count, document modified state, and GUI selection
before and after probe traffic. The before/after snapshots matched.

## Known Limitations

- Only `dispatcher.probe` is registered.
- Executing Python operations cannot be forcibly interrupted; expired results
  are abandoned.
- Dispatcher generation ID is not exposed in the current probe payload.
- Document inspection is not implemented.
- Mutation operations will require stronger transactional cancellation
  semantics.
