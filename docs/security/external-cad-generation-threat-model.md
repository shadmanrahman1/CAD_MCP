# External CAD Generation Threat Model

## Status And Scope

This threat model covers the evaluated external CAD Skills workflow and the
planned OpenCAD interoperability phases. It authorizes only Phase 1
schema-only validation. Future controls are requirements for later reviews,
not approved implementation designs.

Phase 1 reads untrusted JSON bytes from stdin and emits a deterministic
schema-validation report. It does not open artifacts or source, execute code,
parse STEP, persist data, listen on a socket, or interact with FreeCAD.

## Assets

- OpenCAD repository and frozen 006B-006E contracts;
- FreeCAD process, documents, add-on, bridge token, and runtime;
- user files, credentials, environment, browser profile, and network identity;
- future validated artifact bytes and evidence;
- provenance, license, benchmark, and approval records;
- integrity of planning and future runtime dependencies.

## Actors And Inputs

- operator invoking a pinned external workflow;
- untrusted model-generated Python;
- untrusted producer-submission JSON;
- untrusted STEP and derivative bytes;
- untrusted upstream/dependency updates;
- native CAD parsers;
- raw Viewer and browser content;
- future local service callers;
- future human approver and lifecycle automation.

An authenticated local user, another same-user process, malware, browser
content, and a malicious artifact are considered potential adversaries at
later boundaries.

## Current Phase 1 Boundary

```text
operator or external workflow
    -> bounded untrusted JSON bytes on stdin
one-shot schema sidecar
    -> deterministic shape-only report on stdout
```

The report asserts only syntax and schema conformance. All producer hashes,
paths, sizes, units, licenses, provenance, timestamps, and reproducibility
values remain unverified claims.

Phase 1 has no artifact root, sealed handle, spool, broker, Task Scheduler
task, elevated identity, DACL transition, quarantine, VHDX, parser VM, content
store, approval key, event ledger, or retrieval channel.

## Future Trust Boundaries

### External Generator To Artifact-byte Intake

A later gate must define:

- who copies operator-selected bytes;
- authenticated request and queue selection;
- exact Windows owner/DACL/inheritance/integrity descriptors;
- handle-relative NT API sequence;
- no-follow/reparse/hard-link/file-ID checks;
- compare-and-swap state transitions and crash recovery;
- realistic descriptor, payload, filesystem, and global capacity limits.

String path checks, `resolve()` alone, `CreateFileW` pathname reopening, and a
caller-controlled root are insufficient.

### Artifact-byte Intake To STEP Parser

A later gate must define a disposable no-network runtime, exact expected
inventory, VM configuration digest, Job Object enforcement, read-only input,
bounded typed output, host collection protocol, failure recovery, and
unavailable semantics. Host OpenCAD code must not load OCP/OCCT for this
boundary.

### Validated Bytes To Publication And Approval

A later gate must define evidence subjects/issuers, required evidence roles,
runtime/source/native-library derivations, immutable publication, encryption,
broker-mediated retrieval, signed owner requests, key registry, anti-rollback,
trusted time, revocation, retention, and two-phase deletion.

### Validated Artifact To Viewer

A later gate must replace the raw Viewer with a restricted wrapper using one
fixed immutable root, capability authentication, Host/Origin checks, no
mutable/reveal/export/root-switch routes, no outbound network, an ephemeral
browser profile, and deterministic cleanup.

### Approved Artifact To FreeCAD

A later mutation milestone must require fresh approval, GUI-thread execution,
transaction, expected-delta validation, rollback, timeout, generation
isolation, and native-history honesty.

## Threats And Phase 1 Controls

### Generated-code Execution

Threats:

- filesystem, environment, credential, network, subprocess, native-library,
  and persistence access;
- execution in FreeCAD/OpenCADBridge;
- dynamic imports, `eval`, `exec`, or undeclared outputs.

Phase 1 control: no generated source is accepted, imported, parsed, or
executed. Source appears only as bounded producer claim fields.

Static AST checks used during external evaluation are triage, not sandboxing.
Any future worker requires OS-enforced isolation and adversarial evidence.

### Manifest Confusion

Threats:

- unknown fields or coercion;
- producer claims masquerading as validator results;
- malformed JSON, duplicate keys, excessive depth, and resource exhaustion;
- path collisions and ambiguous digest domains;
- raw exception or host-data leakage.

Phase 1 controls:

- exhaustive closed JSON Schemas;
- two structurally separate record types;
- strict UTF-8 JSON, duplicate-key rejection, depth/size bounds;
- lexical path and cross-collection case-fold uniqueness;
- RFC 8785 canonicalization and domain-separated SHA-256;
- deterministic closed errors;
- no timestamp or host identity in reports;
- fixed stderr for internal/usage failures.

Residual risk: schema-valid producer values are still unverified claims. UI and
documentation must never label them artifact-validated.

### Filesystem Escape And Replacement

Threats:

- absolute/UNC/device/ADS/traversal syntax;
- symlink, junction, mount, hard-link, case, short-name, and race escape;
- artifact replacement after hashing.

Phase 1 control: no referenced path is opened or resolved. Lexical validation
only reduces ambiguity and is explicitly not containment.

Future artifact-byte intake remains blocked pending an exact reviewed Windows
handle protocol and race tests.

### Parser And Native-library Exploitation

Threats:

- malformed STEP exploiting parser/native DLLs;
- CPU, memory, process, thread, output, or disk exhaustion;
- parser output replacement or VM persistence;
- poisoned runtime bytes.

Phase 1 control: no parser/native CAD dependency or artifact byte is loaded.
Future parser work remains unauthorized.

### Supply-chain Drift

Threats:

- moving branches/installers;
- ignored/untracked runtime bytes;
- stale wheels, DLLs, editable installs, user-site leakage;
- plugin bundles enabling fabrication/device features.

Controls:

- exact upstream commit and external checkout;
- Phase 1 has no upstream runtime dependency;
- clean-wheel Python 3.11 implementation test;
- exact repository inventory and forbidden-import guards;
- future runtimes require expected inventories, locks, SBOM/license reports,
  native-library sets, poison tests, and independent review.

### Viewer Exposure

Observed raw Viewer threats:

- junction/root escape and root activation;
- hostile-Origin calls;
- path disclosure and mutable routes;
- outbound GitHub API requests;
- process/listener/browser cleanup failures.

Control: raw Viewer is prohibited. Phase 1 has no browser/listener/Viewer.

### Approval And Lifecycle Confusion

Threats:

- technical validation mistaken for human approval;
- unauthorized/replayed approval;
- key/ledger/clock rollback;
- ciphertext metadata substitution;
- revoked retrieval or incomplete deletion.

Phase 1 control: no approval, receipt, publication, encryption, retrieval,
retention, event, or deletion record exists. A schema-valid report grants no
capability.

Future lifecycle work remains blocked until exact signed-request,
key-registry, TPM/ledger recovery, trusted-time, encryption, and two-phase
deletion contracts pass review.

### Licensing And Provenance Laundering

Threats:

- producer SPDX or provenance claim treated as verified;
- missing transitive/native license;
- external catalog/fabrication terms ignored;
- copied code missing attribution.

Phase 1 control: license/provenance fields are namespaced producer claims only.
They cannot create a validator/evidence record. UI must label them unverified.

Future acceptance requires independently authenticated evidence subjects,
issuers, roles, inventories, NOTICE, SBOM, and SPDX/LicenseRef decisions.

### FreeCAD Scope Creep

Threats:

- MCP/bridge methods added for generation/import;
- upstream code packaged in add-on;
- generated Python executed in FreeCAD;
- STEP imported without transaction/rollback;
- geometry exchange described as native history.

Controls:

- exact Phase 1 file inventory;
- frozen MCP/bridge/add-on/protocol inventories and mutation guards;
- no FreeCAD dependency or launch;
- no installed add-on change;
- import deferred to a mutation milestone;
- `native_feature_history_preservation=false` unless proven.

### Physical-world Effects

Threats: printer, slicer, fabrication provider, catalog download, or device
command.

Control: rejected from current integration. No related package, route, command,
credential, or network capability exists in Phase 1.

## Phase 1 Resource Ceilings

Only JSON-process limits apply:

- input: 262144 bytes;
- nesting: 12;
- ordinary string: 1024 ASCII bytes;
- path: 240 ASCII bytes and 8 components;
- one artifact claim, 16 source claims, 16 notice claims;
- 32 producer warning claims, zero validator warnings, and 64 total validator
  errors including any truncation marker;
- CI wall time: 10 seconds;
- CI output: 524288 bytes.

Claimed artifact/source/notice byte-size bounds are scalar schema limits, not
allocated disk. There is no Phase 1 spool, VHDX, VM, parser, intake,
publication, store, queue, thread pool, or evidence capacity.

## Required Phase 1 Security Tests

- mutate every schema rule and unknown field;
- invalid UTF-8, malformed JSON, duplicate key, depth, exact-limit/one-over;
- cross-path collision and primary mismatch;
- raw/canonical/report digest substitution;
- deterministic stable error sorting, de-duplication, and truncation;
- instrument file, network, subprocess, environment, registry, dynamic import,
  `eval`, and `exec` during request processing;
- sentinel values cannot trigger side effects or appear in output;
- exact file/import/package/executable/MCP/bridge/add-on inventory mutations;
- clean wheels under Python 3.11 with empty cache and no repository path;
- output/exit/stderr bytes and one-shot state.

Tests cannot prove general Python sandboxing; they verify that the narrow
implementation contains no such behavior.

## Acceptance

Phase 1 is acceptable only when it remains a deterministic schema validator,
all checks pass, and a focused implementation/security review approves it.

Artifact-byte intake, generated-source execution, STEP parsing, validated
handoff, approval, service, Viewer, FreeCAD import, and mutation remain
unauthorized regardless of Phase 1 success.
