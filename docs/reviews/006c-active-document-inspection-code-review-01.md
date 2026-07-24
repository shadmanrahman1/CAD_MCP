# 006C Active Document Inspection - Independent Code Review 01

## Executive verdict

The implementation is narrow, well-structured, and passes every requested
automated check, but it is not ready for real GUI smoke. Three statically
reproducible High findings violate approved 006C contracts: an omitted `params`
member reaches dispatcher selection, close/reopen can revive an old document ID
when a proxy is reused, and retry state can misreport an attempt-two getter
failure as `DOCUMENT_CLOSED`. Two Medium error-atomicity/classification defects
also need correction.

The review found no CAD mutation, public MCP document tool, object inspection,
or envelope widening. No production, test, plan, installed add-on, commit, or tag
was changed by this review.

## Critical findings

None.

## High findings

### H1 - Reused FreeCAD proxies can revive a closed document's ID

- **Severity:** High
- **File and line:** `apps/freecad_addon/OpenCADBridge/identity_session.py:116-139`
- **Affected invariant:** Closing a document makes its ID stale; reopening must
  create a new `document_id`; deliberate wrapper/private identity reuse must not
  revive the old mapping.
- **Concrete failure scenario:** Resolve document proxy `D`, close the document
  without an intervening inspection, then let FreeCAD expose the same Python
  proxy `D` for the reopened document. The old weak reference is still live,
  `D` is again in `listDocuments()`, and `target is document` selects the old
  entry, returning the old `document_id`. A direct fake reproducer returned the
  same ID for both lifecycle instances.
- **Why tests missed it:**
  `tests/test_active_document_identity.py:77-86` reopens with a newly allocated
  Python object. Dead-reference coverage also uses a collected object. Neither
  test simulates same-proxy close/reopen, and no close observer or lifecycle
  epoch exists in production.
- **Minimal correction:** Add narrow, GUI-thread-owned close/removal lifecycle
  tracking, such as a reviewed FreeCAD document observer that tombstones or
  removes the matching entry before reuse. If the runtime cannot prove that
  lifecycle boundary, fail closed with `FREECAD_INSPECTION_FAILED`; weakref plus
  current live-set membership alone is insufficient.
- **Required regression test:** Resolve a proxy, deliver a close/removal event,
  reuse that exact proxy object as live, and assert a new `document_id`. Also
  assert that absent/unreliable lifecycle tracking fails closed instead of
  reusing the ID.

### H2 - Omitting `params` is accepted and can reach the dispatcher

- **Severity:** High
- **File and line:**
  `packages/protocol/opencad_protocol/envelope.py:46-54` and
  `apps/freecad_addon/OpenCADBridge/bridge_server.py:284-286,416-459`
- **Affected invariant:** `document.get_active` accepts exactly `{}`; every other
  request shape must return bridge-level `INVALID_DISPATCH_PARAMS` before
  dispatcher lookup, queue/pending insertion, Qt emission, adapter access, or ID
  allocation.
- **Concrete failure scenario:** Send an authenticated, otherwise valid
  `document.get_active` request with no `params` member. `RequestEnvelope`
  substitutes `{}`, method validation succeeds, and the handler proceeds to the
  dispatcher. With no dispatcher, the observed wire error was
  `DISPATCHER_UNAVAILABLE`; with a running dispatcher, the operation can execute.
- **Why tests missed it:** The request helper in
  `tests/test_document_get_active_bridge.py:184-196` always emits `params`, and
  the invalid-param matrix tests values but not member omission.
- **Minimal correction:** Enforce presence of the `params` member for this
  dispatched method before constructing the method-specific request. Keep the
  generic frozen envelope behavior unchanged if other methods rely on its
  default.
- **Required regression test:** Omit `params` over the real socket path and
  assert `INVALID_DISPATCH_PARAMS`, `retryable=false`, unchanged queue/pending
  counters, zero Qt emits/adapter calls, and no document/snapshot IDs.

### H3 - Attempt-one disappearance can override the real attempt-two failure

- **Severity:** High
- **File and line:**
  `apps/freecad_addon/OpenCADBridge/readonly_adapter.py:80-82,125-151,176-196`
- **Affected invariant:** `DOCUMENT_CLOSED` describes terminal disappearance;
  getter failures and repeated non-disappearance instability must return
  `FREECAD_INSPECTION_FAILED` with the applicable stable message code.
- **Concrete failure scenario:** Attempt one observes document A and then A
  disappears, setting `observed_disappearance=True`. Attempt two starts with
  document B, but B's required field getter raises. `last_failure_code` becomes
  `document_field_read_failed`; after the loop, the stale global disappearance
  flag wins and the response is incorrectly `DOCUMENT_CLOSED`. This was
  reproduced directly against the adapter.
- **Why tests missed it:** Existing tests independently cover close, getter
  failure, active switching, and scalar instability, but do not combine an
  attempt-one disappearance with a different attempt-two failure.
- **Minimal correction:** Classify the final outcome from the terminal attempt,
  or keep disappearance state per attempt. Return `DOCUMENT_CLOSED` only when
  the second attempt itself establishes terminal disappearance under the
  approved semantics.
- **Required regression test:** Use A -> `None` on attempt one, then a live B
  whose getter fails on attempt two. Assert `FREECAD_INSPECTION_FAILED` with
  `document_field_read_failed` and no document/snapshot allocation. Add the same
  cross-attempt case for terminal switching/instability.

## Medium findings

### M1 - The invalid-param shortcut can relabel a malformed envelope

- **Severity:** Medium
- **File and line:** `apps/freecad_addon/OpenCADBridge/bridge_server.py:268-286,374-414`
- **Affected invariant:** Malformed envelopes remain bridge-level
  `INVALID_REQUEST`; method-param classification happens only after required
  envelope fields are validated.
- **Concrete failure scenario:** An authenticated `document.get_active` request
  omits `protocol_version` and supplies `params:null`. The version precheck only
  rejects a present mismatch, then the invalid-param shortcut runs before
  `RequestEnvelope.model_validate`. The observed wire response was
  `INVALID_DISPATCH_PARAMS`, not `INVALID_REQUEST`.
- **Why tests missed it:** Malformed tests cover invalid JSON and an unknown
  envelope field, but not a missing required envelope field combined with
  invalid params.
- **Minimal correction:** Validate all required envelope fields and
  authentication prerequisites before the narrow param-error shortcut, while
  preserving the guarantee that invalid params never dispatch.
- **Required regression test:** Omit each required envelope field while using an
  invalid param type and assert the established malformed/authentication error
  precedence, zero dispatcher activity, and exact request-ID behavior.

### M2 - ID generation is neither exception-normalized nor atomic across doc/snapshot minting

- **Severity:** Medium
- **File and line:** `apps/freecad_addon/OpenCADBridge/identity_session.py:127-139,152-166`
- **Affected invariant:** Identity-allocation failures map to sanitized
  `FREECAD_INSPECTION_FAILED`, and a failed attempt must not retain a minted
  document or snapshot ID.
- **Concrete failure scenario:** If the random-byte provider raises while
  minting a document or snapshot ID, the raw exception escapes
  `IdentitySessionError` and the dispatcher converts it to the unrelated
  bridge-level `GUI_THREAD_EXECUTION_FAILED`. If document-ID generation succeeds
  but snapshot generation returns invalid bytes, the document ID is already
  inserted into `_issued_ids` even though no result or entry is committed.
  A direct reproducer surfaced the raw provider `RuntimeError`; the partial-ID
  path follows from the immediate mutation at line 165.
- **Why tests missed it:** The injected byte source always succeeds. Tests cover
  weakref failure but not random-source exceptions, malformed output after the
  first of two ID allocations, or issued-ID rollback.
- **Minimal correction:** Normalize random-provider failures to
  `IdentitySessionError("identity_generation_failed")`; generate and validate
  both candidate IDs before atomically committing `_issued_ids` and the entry.
- **Required regression test:** Inject a provider that raises, and one that
  succeeds for the document candidate but fails for the snapshot candidate.
  Assert `FREECAD_INSPECTION_FAILED/identity_generation_failed`, no raw text,
  unchanged issued-ID and entry counts, and a clean successful retry.

## Low findings

None.

## Confirmed implementation properties

- **Envelope separation:** Frozen `ResponseEnvelope.error` remains
  `ErrorDetails`. Domain success and domain errors are serialized as top-level
  `InspectionResultEnvelope`; dispatcher/auth/validation errors stay in
  `ResponseEnvelope`. No nested inspection envelope was found.
- **Param validation:** Explicit non-object and non-empty-object params are
  rejected before submission with `INVALID_DISPATCH_PARAMS`; H2 covers the
  omitted-member gap and M1 covers malformed-envelope precedence.
- **GUI-thread access:** FreeCAD active-document, document scalar, live-set, and
  proxy identity reads are confined to the statically registered dispatcher
  operation. Handler threads serialize protocol-safe dicts only.
- **IdentitySession:** IDs use 128 CSPRNG bits, 22-character unpadded base64url
  tokens, frozen type validation, in-memory state, GUI-thread assertions,
  weakrefs, and lock-protected map/mint mutation. Same live proxy and label
  rename preserve IDs; snapshots refresh. H1 and M2 qualify lifecycle/failure
  safety.
- **Two-attempt capture:** The adapter performs exactly two bounded attempts
  without sleep, polling, recursion, recompute, or object enumeration. Scalars
  and active identity are read twice, and discarded unstable attempts normally
  mint no IDs. H3 qualifies terminal classification.
- **ID timing:** Normal ID resolution occurs only after active identity,
  before/after scalars, sanitization, live-set membership, and session state pass.
- **Field mapping:** All frozen `DocumentSummary` fields are populated. Object
  count uses `len(doc.Objects)`; modified state requires callable
  `isModified()` and fails closed; recompute status is always `unknown` with
  empty ID lists and `RECOMPUTE_STATUS_UNAVAILABLE`.
- **Error sanitation:** Adapter and bridge paths expose stable schema/code data
  and suppress raw getter exceptions. Retryability is frozen by protocol
  validation. M2 covers the incorrect error category for random-source failure,
  not external raw-text leakage through the dispatcher.
- **Lifecycle reset:** Start constructs fresh identity, dispatcher operation,
  dispatcher generation, and server state. Stop detaches builtins ownership,
  stops dispatcher/server, and clears identity. Existing abandonment and old
  generation completion isolation remain intact.
- **Packaging isolation:** Both new modules are in `ADDON_FILES`; the build
  removes the prior destination first and copies the protocol package. Staged
  fresh-process tests remove repository paths and exercise package and FreeCAD
  entry-file import modes.
- **Scope containment:** No public MCP document tool, object listing,
  `ObjectSummary` runtime, mutation, recompute, save/open/export, arbitrary
  Python, filesystem document access, database, graph memory, CAD-IR, RAG, or
  screenshot feature was added.

## Verification results

- `git diff --check` - PASS. Exit 0; nine LF-to-CRLF normalization warnings for
  tracked modified files, with no whitespace errors.
- `uv run ruff check .` - PASS: `All checks passed!`
- `uv run ruff format --check .` - PASS: `53 files already formatted`.
- `uv run pyright` - PASS: `0 errors, 0 warnings, 0 informations`.
- `uv run pytest` - PASS: `300 passed in 65.00s` on Python 3.11.15.
- `.\scripts\build-freecad-addon.ps1` - PASS; staged output:
  `F:\Skill_WORK\CODE\MCP\dist\freecad-addon\OpenCADBridge`.
- `uv run pytest tests/test_document_get_active_protocol.py tests/test_active_document_identity.py tests/test_active_document_adapter_fake.py tests/test_document_get_active_bridge.py tests/test_addon_packaging.py tests/test_addon_commands.py tests/test_dispatcher.py tests/test_scope_guards.py` - PASS: `90 passed in 13.69s`.
- Review-only direct reproducers confirmed H1, H2, H3, M1, and the exception
  branch of M2 without modifying repository files or launching FreeCAD.

## Real-FreeCAD-only risks

- Whether FreeCAD 1.1.1 document proxies support reliable weak references.
- The exact close/reopen wrapper behavior and the supported document-observer
  lifecycle API. H1 remains a fake-testable code defect regardless of what the
  real runtime happens to do.
- Whether `Document.isModified()` is callable, read-only, and stable for the
  supported fixtures.
- Active-document switching and close timing under the real Qt event loop.
- Installed entry-file loading after add-on replacement; staged loader tests
  pass, but no installed add-on was changed or launched in this review.
- Read-only APIs for selection, workbench, undo/transaction, and recompute-state
  non-mutation evidence.

## Scope assessment

PASS. The diff remains within active-document inspection, minimal identity and
lifecycle wiring, packaging, and tests. The findings require narrow corrections
inside those same ownership boundaries and do not justify a broad refactor or
new public capability.

## Code-review recommendation

FIX BEFORE REAL GUI SMOKE
