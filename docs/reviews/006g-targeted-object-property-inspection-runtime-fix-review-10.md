# 006G targeted object property inspection - runtime fix review 10

## Scope and disposition

This is a fresh independent pre-smoke review following runtime fix review 09. I
inspected the current lifecycle observer/tracker boundary, the lifecycle
regressions, identity resolution, object listing and targeted inspection, and
the bridge-level delete/omit/recreate/rotate regression. I did not run FreeCAD
and did not modify production code, tests, scripts, or evidence.

No blocking finding remains. The `object_proxy.Document` acquisition is now
isolated from membership evaluation. Only failure of that initial acquisition
can enter the invalid-proxy allowance, and the tracker predicate accepts it
only for exactly one matching, still-pending tombstone. All membership failures
are indeterminate or explicitly fail closed and cannot reach that allowance.

## Boundary review

- `slotChangedObject` performs its owner-thread check before reading the proxy.
  Its first `try` covers only `object_proxy.Document`; a failure then calls the
  read-only `is_exact_pending_deleted_object` predicate and returns. A
  nonmatching, duplicate, consumed, inactive, or already-unavailable case
  fails object lifecycle capability.
- The predicate at `document_lifecycle.py:135-147` does not dereference the
  invalid proxy, allocate an identity, consume a tombstone, advance a revision,
  or create a lifecycle record. It requires one exact proxy-reference match
  whose tombstone is still `pending_recreate`. Consequently the permitted
  callback cannot create or restore identity state.
- Membership evaluation is a separate operation at
  `document_lifecycle.py:1261-1265`. An unexpected helper exception calls
  `fail_object_closed` directly. It is no longer confused with a failed
  `Document` read.
- The tri-state helper at `document_lifecycle.py:1286-1302` contains acquisition
  and call of `getObject`, the proxy `Name` read, the current-document check,
  and exact proxy comparison in its guarded evaluation. A raising accessor,
  missing or noncallable accessor, raising callable, invalid name, noncurrent
  document, or any unexpected exception yields `None`. A current document with
  a valid name yields `False` only when a successful lookup proves that the
  name does not resolve to the exact proxy.
- `listDocuments` availability, invocation, return type, and exact document
  membership are guarded at `document_lifecycle.py:1304-1314`. Any uncertainty
  becomes a noncurrent result, which the tri-state caller maps to `None`, not
  proven absence.
- `mark_object_changed` accepts a terminal no-op only for one exact tombstone,
  retained `pending_recreate`, exact `False` membership, a second readable
  `Document` equal to the live document carrying the tombstone epoch, and a
  second readable `Name` equal to the deletion name
  (`document_lifecycle.py:843-870`). A changed value or failed reread falls
  closed. `None`, retained membership (`True`), duplicate exact tombstones, and
  consumed tombstones all fail closed.

## Regression and identity review

- The focused regressions prove the sole invalidated-proxy allowance, retained
  tombstone and revision stability, survivor continuity, raising `getObject`
  invocation, raising accessor acquisition, unexpected membership-helper
  failure, rename, document move, retained membership, and post-recreate old
  proxy rejection (`tests/test_object_lifecycle.py:133-404`).
- The tracker remains anti-resurrection by construction: the accepted terminal
  callback leaves zero live records and the pending tombstone authoritative;
  exact old proxies remain barred from probing and registration. Fresh
  recreation still requires a distinct proxy, matching document epoch/name,
  one matching tombstone and candidate, and create confirmation.
- The bridge regression at
  `tests/test_object_listing_adapter_fake.py:197-253` reconfirms that the old
  object ID is stale immediately after deletion, the deleted Cylinder is
  omitted, the surviving Box keeps its ID, the recreated Cylinder receives a
  different ID, and the old ID remains stale after recreation. This exercises
  the listing and targeted-inspection round trip rather than lifecycle state
  alone.
- Wrong-thread callbacks, duplicate deletion, alias/name drift, document drift,
  stale-proxy callbacks after recreation, and candidate/tombstone mismatch
  remain fail closed in the reviewed regression surface.

## Non-FreeCAD verification

- `uv run pytest -q tests/test_object_lifecycle.py tests/test_object_listing_adapter_fake.py`:
  52 passed. The only warning was inability to update the local pytest cache.
- Focused Ruff check and format check across lifecycle, identity, listing,
  targeted inspection, and both regression files: passed.
- Focused Pyright across the same surface: zero errors and warnings.
- The parent-reported complete gate of 787 tests plus Ruff, format, Pyright,
  Bandit, pip-audit, pending-evidence validation, and diff checks is
  acknowledged.

READY FOR REAL GUI SMOKE
