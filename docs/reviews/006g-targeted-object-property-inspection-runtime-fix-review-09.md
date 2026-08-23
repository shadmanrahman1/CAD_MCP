# 006G targeted object property inspection - runtime fix review 09

## Scope and disposition

This is a fresh independent focused review of the remediation for runtime fix
review 08. I inspected the lifecycle tracker and observer, identity resolution,
object listing, targeted inspection, the lifecycle regressions, and the
bridge-level delete/omit/recreate/rotate regression. I did not run FreeCAD and
did not modify production code, tests, scripts, or evidence.

The tracker-side terminal no-op is now narrow: it requires exactly one exact
proxy tombstone, `pending_recreate`, an exact `False` membership result, the
unchanged readable deletion name, and the same live document proxy and document
epoch. The reviewed tests cover callable-lookup failure, readable rename and
move while absent, retained membership, post-recreate callbacks, duplicate
delete, and wrong-thread callbacks. One exception path around acquisition of
the lookup itself still converts indeterminate membership into a successful
terminal no-op, so another real-GUI smoke is not yet justified.

## Finding

### High - a raising `getObject` accessor bypasses the tri-state fail-closed path

`_current_membership_status` acquires `document.getObject` before its `try`
block (`document_lifecycle.py:1289`). If that attribute access raises, the
exception escapes to the broader `slotChangedObject` handler
(`document_lifecycle.py:1255-1261`). For an exact pending deleted proxy, that
handler treats the exception as if the proxy itself had become unreadable and
returns without failing object lifecycle availability.

I reproduced this in memory without FreeCAD: after create and delete, I removed
the proxy from the fake document, changed `getObject` to a raising descriptor,
and delivered the terminal change callback. The resulting state was
`object_available=True`, zero live records, and one retained tombstone. A
raising membership-evidence accessor is indeterminate, not exact proven
absence. The same broad catch can also mask an unexpected exception escaping
the membership helper. The current regression at
`tests/test_object_lifecycle.py:228-254` covers a callable `getObject` whose
invocation raises, but not failure while acquiring the callable.

Keep the invalid-proxy allowance narrow by separating the initial
`object_proxy.Document` read from membership evaluation. Acquisition and
invocation of `getObject`, document-currentness checks, and name reads should
all produce `None` on failure and proceed to `mark_object_changed`, which then
fails closed. Add a regression for a raising `getObject` descriptor and, if the
observer retains a broad exception guard, a regression proving that an
unexpected membership-helper error is not accepted as an invalid-proxy
terminal callback.

## Confirmed safeguards

- Missing or non-callable lookup, noncurrent document, invalid name, and a
  callable lookup that raises produce indeterminate membership and fail closed.
  Exact retained membership produces `True`; an exact callable lookup in a
  current document with a valid name produces `False` only when that name does
  not resolve to the exact proxy.
- The tracker-side no-op checks exact proxy identity and tombstone cardinality,
  requires `pending_recreate`, compares the readable name with the deletion
  name, and requires the readable document to be the live record carrying the
  tombstone's original document epoch. Readable renamed or moved absent
  proxies therefore fail closed.
- Exact alias mismatch, multiple exact tombstones, consumed post-recreate
  tombstones, duplicate deletion, retained membership, and wrong-thread
  callbacks remain fail closed through identity comparison, cardinality,
  one-shot provenance, deletion matching, and the owner-thread guard.
- The intentionally invalidated exact deleted proxy path does not create a new
  lifecycle or identity entry. A failure from
  `is_exact_pending_deleted_object` itself is not swallowed by a nested catch,
  although the broader membership-evaluation masking described above remains.
- The bridge-level regression proves old-ID staleness after deletion, omission
  of the deleted Cylinder, continuity of the surviving Box ID, a rotated ID for
  the recreated Cylinder, and continued rejection of the old ID.

## Non-FreeCAD verification

- `uv run pytest -q tests/test_object_lifecycle.py tests/test_object_listing_adapter_fake.py`:
  50 passed. The only warning was inability to update the local pytest cache.
- Focused Ruff check and format check across lifecycle, identity, listing,
  targeted inspection, and both regression files: passed.
- Focused Pyright across the same surface: zero errors and warnings.
- One read-only in-memory probe reproduced the uncovered raising-accessor
  state described above.
- The parent-reported full gate of 785 tests plus static, security,
  pending-validator, and diff checks is acknowledged; it does not cover this
  accessor-acquisition exception branch.

FIX BEFORE REAL GUI SMOKE
