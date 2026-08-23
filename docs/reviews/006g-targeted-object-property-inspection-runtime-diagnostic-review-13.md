# 006G targeted object property inspection - runtime diagnostic review 13

## Scope and disposition

This is a fresh, focused safety review after failed real-GUI attempt 9. I
inspected `runtime-failure-09.json`, the extended delete-callback diagnostic in
the FreeCAD bootstrap, the capture-side failure formatting, the setup-process
regression, the controller teardown path, and the fixed final-evidence
manifest. I did not run FreeCAD and did not modify production code, tests,
scripts, or evidence.

No blocking finding remains. The extension classifies the non-null terminal
callback proxy using only bounded literal statuses and exact-reference
booleans. It does not serialize any value read from a FreeCAD proxy, and it
does not change the successful evidence path or production bridge behavior.

## Attempt-9 evidence and diagnostic fit

- The sanitized attempt-9 record narrows the failure to an exact-proxy
  `changed` callback after the accepted exact-proxy `deleted` callback. Object
  lifecycle capability is available before removal and unavailable after it,
  while the object event sequence advances from 158 to 159. The failure code
  records only that this is the non-null-`Document` case; it does not claim
  what document or name the proxy carries.
- The same record confirms that the native fixture matrix, 100 sequential
  calls, 12 bounded concurrent calls, public MCP checks, non-mutation
  comparison, label identity, deletion action, and old-ID stale rejection had
  passed before the post-delete list failed.
- Attempt-9 cleanup records no listener, FreeCAD process, temporary profile,
  or persisted token, with installed parity preserved and no raw exception
  persisted. The failed attempt is not represented as final PASS evidence.
- The added classifications directly answer the remaining bounded runtime
  question: whether the exact terminal proxy exposes a readable document,
  whether its name is merely string-typed, whether the document is still an
  exact member of FreeCAD's live-document set, and how `getObject(Name)`
  categorizes the callback proxy.

## Bounded categorical output

- Every event starts with a literal `kind` selected only by the three observer
  methods (`created`, `deleted`, or `changed`) and an `exact_proxy` boolean
  computed with `is`. The property-name callback argument is ignored.
- A changed event's `document_status` can only be `raised`, `none`, or
  `non_null`. The actual document proxy is never placed into the event.
- Its `name_status` can only be `raised`, `string`, or `other`. The actual name
  is used only as an input to the read-only lookup and is never serialized,
  formatted, or retained in the event.
- Its `document_live_status` can only be `exact`, `absent_or_invalid`, or
  `raised`. The live-document mapping, keys, and document proxies are never
  emitted.
- Its `lookup_status` can only be `access_raised`, `unavailable`,
  `call_raised`, `exact`, `none`, or `other`. The lookup callable, result, and
  exception are never emitted.
- `_record` stops appending once 32 events exist. Additional callbacks can
  only set the single `event_overflow` boolean. There is no unbounded secondary
  collection or string accumulator.
- The diagnostic has no output field for an actual name, document, reference,
  representation, object or session ID, path, port, process ID, token, or
  exception text. It never calls `repr`, `str`, `id`, `hash`, or an equivalent
  formatting operation on a callback value.

## Read-only behavior and observer lifetime

- The extension performs only reads: `Document`, `Name`,
  `FreeCAD.listDocuments()`, exact identity comparisons over the returned
  mapping values, access/callability inspection of `getObject`, and
  `getObject(Name)`. The lookup result is classified by exact identity,
  `None`, or other. It sets only fields on its private diagnostic event.
- The diagnostic is attached immediately before the already-required delete
  operation. It does not add a CAD mutation, recompute, transaction, identity
  mutation, lifecycle-state mutation, production hook, or worker-thread
  access. The surrounding removal and recompute remain the deliberate runtime
  lifecycle exercise.
- `removeDocumentObserver(diagnostic)` is in the action's `finally` block, so
  snapshot, removal, callback, or recompute failure cannot skip the detach
  attempt. The observer is held only by the local action and FreeCAD while
  attached; it is not stored in production state or on the application.
- If detachment itself raises, the action fails closed and the controller's
  outer `finally` force-stops the owned FreeCAD process. The controller then
  checks known listeners, clears the credential and runtime environment, and
  deletes only its validated temporary child root. Thus the diagnostic cannot
  survive the controlled process boundary.

## Failure formatting and final-evidence isolation

- Capture formats `lifecycle_diagnostic` only when the post-delete listing has
  no value and a typed error exists. The prefix includes only the typed error
  code and message code. The formatted diagnostic itself consists of the
  literal classifications above, booleans, and bounded lifecycle counts/event
  sequence; it cannot acquire a proxy value through JSON serialization.
- The successful path deliberately constructs a new delete/recreate
  observation from a small allowlist and omits `lifecycle_diagnostic`.
  Consequently the callback events and classifications do not enter
  `identity-lifecycle.json` or another final PASS artifact.
- The final manifest remains the fixed 11-artifact set and contains no runtime
  diagnostic artifact. The bootstrap and capture are harness scripts, not
  staged OpenCADBridge production modules; staged/installed parity remains a
  separate controller check.
- The setup-process regression pins the 32-event ceiling, exact-proxy-only
  expression, absence of `repr(`, reviewed staging/install parity, hidden
  owned process, forced failure cleanup, token non-printing, strict evidence
  mode, and action-8 shutdown. Direct source inspection additionally confirms
  that every newly added classification branch assigns one of the enumerated
  literal values above.

## Non-FreeCAD verification

- Parent-reported full gate: 788 tests passed together with static, security,
  dependency-audit, pending-evidence-validator, and diff checks.
- Fresh focused `tests/test_setup_process.py`: 11 passed. The only warning was
  the existing inability to update the local pytest cache.
- Focused Ruff on the reviewed Python harness and setup test passed; focused
  Pyright reported zero errors or warnings; PowerShell AST parsing of the
  controller passed.

The next controlled run must still treat these classifications as diagnostic
facts only. It must not convert attempt 9 or a further failed attempt into
milestone PASS evidence.

READY FOR BOUNDED RUNTIME DIAGNOSTIC
