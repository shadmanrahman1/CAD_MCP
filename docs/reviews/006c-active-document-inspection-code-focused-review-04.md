# 006C Active Document Inspection Code Focused Review 04

## Remaining Blockers

### High: exceptional Stop can orphan the observer

`stop_bridge()` removed the global runtime handles before shutdown, then called
dispatcher and server Stop without unconditional cleanup. A raised
`server.stop()` skipped observer detach and identity clear, leaving FreeCAD
owning the observer and retaining a non-weakref document proxy while the add-on
had discarded its handles.

Required correction: observer detach and identity clear must run even when
dispatcher or server shutdown raises. Add a regression with an allocated
non-weakref document and a failing server Stop.

## Runtime Defect Assessment

The real weakref incompatibility was classified correctly. An observer-backed
callable reference is a narrow compatible fallback, but exceptional shutdown
must be corrected before it is safe.

No `id(document)`, name, label, path, hash, or repr identity fallback was
found.

## Strong-reference Lifecycle Verdict

Normal close, fail-closed, detach, and session-clear paths release retained
references. Exceptional command shutdown is unresolved.

## Same-proxy Identity Verdict

Pass. The lifecycle and identity entry share the same private callable;
close invalidates both views, and reuse receives a fresh epoch and document ID.

## Threading And Lock Verdict

Pass for inspection and callback execution. The blocker is cleanup control
flow, not lock ordering.

## Error And Envelope Verdict

Pass. Lifecycle failures remain structured and sanitized, and atomic
document/snapshot allocation remains intact.

## Regression-test Verdict

- Focused pytest: `120 passed`
- Ruff: passed
- Pyright: 0 errors
- `git diff --check`: passed with existing line-ending warnings
- Failed-Stop cleanup coverage: missing

## Packaging And Scope Verdict

Pass. Staged modules and loader tests pass. No public MCP document tool,
mutation, object listing, recompute, arbitrary Python, or filesystem RPC was
introduced.

## Real-FreeCAD Rerun Risks

After correction, rerun observer attach/detach, non-weakref inspection,
close/reopen, Stop/Start identity reset, listener cleanup, callback threading,
and `isModified()`.

## Recommendation

`FIXES STILL REQUIRED`
