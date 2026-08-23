# 006G targeted object property inspection - runtime fix review 14

## Scope and disposition

This is a fresh architecture- and security-focused review after real-GUI
attempt 10. I inspected the sanitized attempt-10 failure record, runtime fix
reviews 08, 09, 10, and 12, runtime diagnostic review 11, the current lifecycle
tracker and observer, identity resolution, object listing, targeted inspection,
the lifecycle regressions, and the bridge-level delete/list/recreate round trip.
I did not run FreeCAD and did not modify production code, tests, scripts, or
evidence.

No blocking finding remains. The revised exception does not infer deletion
from mutable proxy fields or membership. It recognizes only the proxy already
bound by exact reference to one pending tombstone and leaves the post-delete
state unchanged. Because deletion has already removed the corresponding live
lifecycle record, pending-create epoch, and opaque-ID entry, ignoring later
change notifications for that exact proxy cannot restore or mint identity.

## Attempt-10 evidence and invariant fit

- Attempt 10 records an exact `deleted` callback followed by an exact `changed`
  callback. At the latter callback, `Document` was non-null, the document was
  still the exact live document, `Name` remained a string, and lookup still
  returned the exact deleted proxy. The object event sequence advanced exactly
  once, from 158 to 159, proving that deletion committed before the terminal
  change disabled object lifecycle capability.
- The attempt had already passed the fixture matrix, 100 sequential calls, 12
  concurrent calls, public MCP, non-mutation, label identity, deletion
  acknowledgement, and old-ID stale rejection. Its cleanup record reports no
  listener, FreeCAD process, temporary profile, or persisted token, and keeps
  installed parity true. The failure artifact contains stable classifications,
  not raw exceptions, paths, credentials, ports, process IDs, or opaque IDs.
- `slotChangedObject` now checks the owner thread and then calls the exact
  pending-tombstone predicate before reading `Document`, `Name`, membership, or
  any other proxy state (`document_lifecycle.py:1233-1244`). The predicate is
  read-only, requires active object capability, uses exact `is` comparison, and
  succeeds only for one matching pending tombstone
  (`document_lifecycle.py:135-148`). This directly covers the ordering observed
  in attempt 10 without trusting its retained membership.
- The tracker repeats the same guard before normal change processing
  (`document_lifecycle.py:832-855`). Its return reuses the immutable current
  state: it does not advance revision or event sequence, alter tombstone
  provenance, add a recreate candidate, create a live record, or add an
  identity entry.

## Anti-resurrection and external-read review

- `mark_object_deleted` first removes the deleted proxy's sole live lifecycle
  record, pending-create epoch, and every object identity entry carrying that
  lifecycle epoch, and only then commits the pending tombstone
  (`document_lifecycle.py:781-829`). The old opaque ID is therefore stale before
  the ignored terminal callback occurs.
- Targeted inspection begins with `resolve_object_id`; resolution requires one
  current identity entry and one exact live lifecycle record, then revalidates
  document, name, lookup, and collection membership
  (`identity_session.py:340-420`). The deleted entry and record are absent, so
  the old ID cannot reach property reads. The targeted adapter performs this
  resolution twice and revalidates again before commit
  (`targeted_object_adapter.py:116-217`).
- Object listing can mint an ID only after each enumerated proxy passes
  `probe_object` and remains current through the second acquisition and final
  revalidation (`object_listing_adapter.py:130-307`). `probe_object` rejects an
  exact tombstoned proxy before reading its name and fails object capability;
  it also rejects a different wrapper that collides with the tombstone's
  document epoch and deletion name (`document_lifecycle.py:444-491`). Thus a
  retained, renamed, moved, or otherwise indeterminate exact proxy is harmless
  while it is not read, and any external listing/probe that actually encounters
  it fails closed.
- Direct live registration and exact create confirmation independently reject
  any proxy referenced by a tombstone (`document_lifecycle.py:543-558,
  657-675`). A changed proxy therefore cannot use the no-op as a path back into
  lifecycle state. A prepared snapshot captured before deletion also cannot
  commit against the newer immutable coordinator state; a provisional snapshot
  for a tombstoned proxy is explicitly rejected
  (`identity_session.py:527-552`).
- A distinct replacement wrapper is not accepted by lazy probing. It must be
  the exact current document member, match exactly one pending tombstone by
  document epoch and name, acquire the one-shot recreate candidate on its
  change callback, and present that exact candidate on create confirmation.
  Confirmation consumes `pending_recreate`, adds a new lifecycle epoch, and
  consequently mints a different object ID. The old proxy can never serve as
  its own candidate because both change and create paths reject exact
  tombstone identity.

I could not construct a supported adapter, tracker, or observer sequence that
restores a live record or identity entry for the exact tombstoned proxy, or
returns it from listing without first hitting a fail-closed lifecycle check.

## Adverse-state review

- Retained membership, successful nonmembership, lookup indeterminacy,
  unreadable fields, rename, document move, and a null document all take the
  same exact-proxy no-op while the one pending tombstone remains authoritative.
  This deliberately supersedes the narrower field- and membership-dependent
  exceptions challenged in reviews 08 and 09: those mutable observations no
  longer grant authority, and their failure cannot create state.
- Multiple tombstones for different historical proxies are safe because the
  exception matches by exact proxy reference. Two matching pending tombstones
  fail the cardinality check. A consumed tombstone has
  `pending_recreate=False`, so the old-proxy change path proceeds to fail
  object capability. Supported state transitions cannot create both a consumed
  and a new pending tombstone for the same exact proxy: exact old proxies are
  barred from recreation and from every live-registration path.
- An alias/different wrapper cannot inherit the old lifecycle or ID. Outside
  the recreation protocol, same-name live-wrapper collisions fail. During
  recreation, a distinct wrapper receives only a candidate and must then be
  confirmed by the exact create callback; that is the intentional fresh-wrapper
  path and rotates identity. If an exact old-proxy create callback arrives, it
  rejects and clears object capability.
- Duplicate deletion has no live record to remove and fails object capability.
  Wrong-thread callbacks fail before proxy access. Both observer and tracker
  enforce the owner-thread boundary, so the precheck cannot be used to bypass
  thread confinement.
- Review 08's retained/indeterminate-membership and renamed/moved objections
  are resolved by making tombstone identity, rather than membership or mutable
  fields, the authority. Review 09's raising-accessor concern is likewise no
  longer relevant to an exact pending tombstone because no accessor is
  evaluated. Reviews 10 and 12's anti-resurrection conclusions remain intact
  and are strengthened for the real ordering now proven by attempt 10.

## Non-FreeCAD verification

- `uv run pytest -q tests/test_object_lifecycle.py tests/test_object_identity.py
  tests/test_object_listing_adapter_fake.py
  tests/test_targeted_object_adapter_fake.py
  tests/test_document_list_objects_bridge.py tests/test_addon_commands.py`: 108
  passed. The only warning was inability to update the local pytest cache.
- The bridge-level regression at
  `tests/test_object_listing_adapter_fake.py:197-256` proves old-ID staleness
  immediately after deletion, omission of the deleted Cylinder, survivor-ID
  continuity, a rotated ID for a distinct recreated Cylinder, and continued
  rejection of the old ID after recreation.
- The lifecycle regressions exercise retained membership at the read boundary,
  rename and move, invalid and null proxies, lookup failure, consumed
  tombstones, exact old-proxy create/change rejection, duplicate deletion,
  wrapper collisions, and wrong-thread callbacks.
- The parent-reported complete gate of 788 tests plus Ruff, formatting,
  Pyright, Bandit, pip-audit, pending-evidence validation, and diff checks is
  acknowledged.

READY FOR REAL GUI SMOKE
