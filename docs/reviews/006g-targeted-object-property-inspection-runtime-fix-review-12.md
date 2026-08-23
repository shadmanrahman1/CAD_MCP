# 006G targeted object property inspection - runtime fix review 12

## Scope and disposition

This is a fresh independent focused review after real-GUI attempt 8. I
inspected `runtime-failure-08.json`, runtime diagnostic review 11, the current
lifecycle observer/tracker boundary, lifecycle regressions, identity
resolution, object listing, targeted inspection, and the bridge-level
delete/omit/recreate/rotate regression. I did not run FreeCAD and did not
modify production code, tests, scripts, or evidence.

No blocking finding remains. The new detached-proxy terminal callback no-op is
limited to one exact, still-pending deletion tombstone and a successful
`Document` read whose result is literally `None`. It performs no state
replacement, name read, membership inference, lifecycle creation, or identity
mutation. The retained tombstone therefore remains authoritative until a
distinct replacement proxy completes the existing one-shot recreation path.

## Attempt-8 diagnosis and remediation fit

- The sanitized attempt-8 record reports the exact callback sequence
  `deleted`, then `changed`, with both callbacks carrying the same proxy. The
  object event sequence advances from 158 to 159, so deletion was accepted
  before the terminal change failed object lifecycle capability. The stable
  failure classification records the successful deleted-proxy `Document`
  read as `None` and the resulting post-delete listing failure. This matches
  the new branch without relying on a proxy representation or raw exception.
- The attempt had already passed the fixture matrix, 100 sequential calls, 12
  concurrent calls, public MCP projection, non-mutation comparison, label
  identity, delete acknowledgement, and old-ID stale rejection. Cleanup
  records no listener, FreeCAD process, temporary profile, or persisted token,
  and installed parity remained true.
- The new branch in `mark_object_changed` first collects tombstones by exact
  proxy identity and enters only when that collection has cardinality one
  (`document_lifecycle.py:843-849`). It then performs the `Document` access in
  its own guarded operation and accepts only `current_document is None` plus
  `pending_recreate` (`document_lifecycle.py:850-859`). `is None` cannot be
  satisfied by equality, falsiness, or a non-`None` detached alias.

## Fail-closed boundary review

- A `Document` access exception is diverted by the observer before membership
  evaluation or `mark_object_changed` (`document_lifecycle.py:1264-1269`). It
  can therefore never reach the new null-`Document` branch. The separately
  reviewed invalid-proxy allowance remains restricted by
  `is_exact_pending_deleted_object` to one exact pending tombstone and does not
  dereference or mutate the proxy or state (`document_lifecycle.py:135-147`).
- A successful non-`None` `Document` read proceeds through tri-state
  membership evaluation. Missing, noncallable, or raising `getObject`, an
  unreadable/invalid `Name`, an unavailable or raising `listDocuments`, or a
  noncurrent document yields indeterminate membership, not proven absence
  (`document_lifecycle.py:1295-1323`). It cannot enter the null branch and
  ultimately fails object capability.
- Exact retained membership produces `True` and fails. Readable rename or move
  is rejected by the deletion-name and live document-epoch checks. A non-`None`
  detached alias is neither `None` nor the live document carrying the
  tombstone epoch, so it also fails. The prior proven-nonmember allowance
  remains limited to exact `False` membership plus unchanged name and document
  identity (`document_lifecycle.py:860-880`).
- Two exact tombstones bypass the cardinality-one branch and fail. A completed
  recreation has `pending_recreate=False`, so a later old-proxy callback cannot
  use either terminal allowance. A duplicate delete has no matching live
  record and fails capability (`document_lifecycle.py:781-795`). The observer
  owner-thread guard runs before any proxy read, and the tracker independently
  rejects a wrong-thread change (`document_lifecycle.py:839-841,
  1258-1263`).

## Tombstone and identity invariants

- Successful deletion removes the live lifecycle record, pending-create epoch,
  and every identity entry for the deleted lifecycle epoch before retaining
  the pending tombstone (`document_lifecycle.py:800-826`). Thus the old opaque
  ID is stale before the terminal callback is considered.
- The accepted null-`Document` branch returns directly from the immutable state
  captured before the callback. It does not consume the tombstone, change its
  provenance, advance revision/event sequence, allocate a lifecycle epoch, or
  add an identity entry. A focused in-memory probe confirmed that the
  coordinator retains the identical state object, zero deleted-object identity
  entries, and the same exact pending tombstone.
- The observer regression at `tests/test_object_lifecycle.py:228-248`
  realistically sets the deleted proxy's `Document` to `None` and delivers
  `slotChangedObject`, preserving object capability with zero live records and
  one tombstone. The surrounding lifecycle regressions cover state/revision
  stability, an unreadable deleted proxy, lookup indeterminacy, rename/move,
  retained membership, post-recreate callbacks, and wrong-thread callbacks.
- The adapter round trip at
  `tests/test_object_listing_adapter_fake.py:197-254` starts from issued IDs,
  deletes Cylinder, applies the null-`Document` terminal change, proves the old
  ID stale, lists only the surviving Box with its original ID, recreates a
  distinct Cylinder proxy, proves a rotated ID, and reconfirms the old ID is
  stale. This exercises targeted resolution and listing behavior, not only
  tracker counters.

## Non-FreeCAD verification

- `uv run pytest -q tests/test_object_lifecycle.py tests/test_object_identity.py
  tests/test_object_listing_adapter_fake.py
  tests/test_targeted_object_adapter_fake.py
  tests/test_document_list_objects_bridge.py tests/test_addon_commands.py`: 108
  passed. The only warning was inability to update the local pytest cache.
- Focused Ruff check and format check across the reviewed production and test
  surface: passed.
- Focused Pyright across the same surface: zero errors and warnings.
- Read-only in-memory probes confirmed null-`Document` state/tombstone
  stability, rejection of two exact tombstones, and rejection of a non-live
  non-`None` document alias.
- The parent-reported complete gate of 788 tests plus static, security,
  dependency-audit, pending-evidence-validator, and diff checks is
  acknowledged.

READY FOR REAL GUI SMOKE
