# 006G targeted object property inspection - runtime fix review 08

## Scope and disposition

This is a fresh independent review of the production root-cause remediation
after real FreeCAD attempt 6. I inspected the sanitized attempt-5 and attempt-6
failure records, runtime diagnostic review 07, the document/object lifecycle
tracker and observer, identity resolution, object listing and targeted
inspection adapters, the bridge-level lifecycle regression, the capture
diagnostic, and controller cleanup. I did not run FreeCAD and did not modify
production code, tests, scripts, or evidence.

The exact-proxy tombstone is still authoritative for stale-ID resolution, and
the bridge-level happy-path regression proves omission, survivor continuity,
fresh-ID rotation, and continued rejection of the old ID. However, the new
terminal-callback no-op is wider than the reviewed exception: it can accept
unproven nonmembership and readable proxy identity drift. Those paths must be
closed before another real-GUI smoke.

## Findings

### High - lookup failure is treated as proven nonmembership

`_FreeCADLifecycleObserver._is_current_member` returns `False` both when
`document.getObject(name)` proves that the exact proxy is not current and when
reading the name or calling the lookup raises. `slotChangedObject` passes that
single boolean to `mark_object_changed`, whose exact pending-tombstone branch
silently returns whenever the value is false. Consequently, a deleted proxy
that is still retained by the document is accepted if the membership lookup
fails transiently.

I reproduced this without FreeCAD by creating and deleting a tracked object,
leaving the proxy in the fake document, making `getObject` raise, and sending
the terminal change callback. Object lifecycle availability remained `True`,
with the tombstone retained and no live record. This is not proven
nonmembership and violates the required fail-closed retained-membership rule.
The normal retained-membership test covers only a successful lookup, so it
does not catch this branch.

The remediation should distinguish exact positive membership, exact proven
absence, and an indeterminate/exception result. Only exact proven absence may
enter the terminal-callback no-op. An indeterminate lookup must fail the object
capability. Add a regression that leaves the proxy retained while
`getObject` (and any other membership evidence used by the implementation)
fails.

### High - readable renamed or moved deleted proxies bypass drift checks

The exact-tombstone early return in `mark_object_changed` compares only proxy
identity, `pending_recreate`, and the membership boolean. It does not compare
the readable current `Name` or `Document` against the tombstone's deletion
name and document epoch before returning. I reproduced three cases after
removing the proxy from its original document: rename while absent, move to a
different live document while absent, and rename plus move while absent. All
three left object lifecycle availability `True` and retained the pending
tombstone unchanged.

The existing renamed/moved test reinserts the proxy into the second document,
so it fails closed because membership is positive; it does not cover absent
identity drift. The accepted no-op must be limited to the exact deleted proxy
still associated with its deletion identity. Readable name or document drift
must fail closed. Add regressions for renamed-absent and moved-absent proxies.
The separately tested invalid-after-delete proxy can remain a narrowly handled
case, but failure while validating a readable proxy must not be converted to
absence.

## Confirmed safeguards

- Attempt 6 is honestly recorded as failed at post-delete lifecycle listing
  with `FREECAD_INSPECTION_FAILED/object_lifecycle_unavailable`; the earlier
  functional matrix, 100 sequential calls, 12 concurrent calls, public MCP,
  non-mutation, label identity, delete action, and stale old ID had passed.
- Failure records 05 and 06 contain stable codes and boolean checkpoints, not
  raw exceptions, credentials, local paths, ports, process IDs, or opaque
  runtime identifiers.
- `mark_object_deleted` removes the old live lifecycle and identity entries
  before retaining the pending tombstone. The object listing path enumerates
  current document members and requires current lifecycle handles, while
  targeted inspection resolves only a unique current live record. The old ID
  therefore remains stale through deletion and recreation.
- The bridge-level round trip proves the intended successful sequence: the old
  Cylinder ID is stale after delete, Cylinder is omitted, the Box survivor ID
  is continuous, the recreated Cylinder receives a different ID, and the old
  ID remains stale afterward.
- Exact alias mismatch, duplicate delete, multiple exact tombstones,
  post-recreate callbacks, and wrong-thread callbacks remain fail-closed by
  identity matching, cardinality checks, the consumed `pending_recreate`
  marker, and the observer owner-thread guard. Tracker failures invoked by the
  invalid-proxy exception branch are not swallowed by a nested blanket catch.
- Capture ordering still requires delete acknowledgement, old-ID stale
  rejection, and successful post-delete absence before recreation. The
  controller requests sequence-8 shutdown only after successful capture; its
  `finally` path stops the owned process, checks learned listener ports, clears
  runtime credentials/environment, validates the temporary cleanup target,
  checks installed parity, and writes cleanup evidence.

## Non-FreeCAD verification

- `uv run pytest -q tests/test_object_lifecycle.py tests/test_object_listing_adapter_fake.py`:
  47 passed. The only warning was inability to update the local pytest cache.
- Focused Ruff check and format check across the lifecycle, identity, listing,
  targeted adapter, capture, and two regression-test files: passed.
- Focused Pyright across the same production, script, and test surface: zero
  errors and warnings.
- Two read-only in-memory probes reproduced the uncovered fail-open states:
  retained membership with a raising lookup, and readable renamed/moved proxy
  drift while absent.
- The parent-reported complete gate of 782 tests plus Ruff, formatting,
  Pyright, Bandit, pip-audit, pending-evidence validation, and diff checks is
  acknowledged, but it does not exercise these two adverse branches.

FIX BEFORE REAL GUI SMOKE
