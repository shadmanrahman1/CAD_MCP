# ADR-0005: External CAD Artifact Backend

- Status: Proposed
- Date: 2026-07-29
- Decision owners: OpenCAD Forge maintainers
- Depends on: ADR-0002, ADR-0003, ADR-0004
- Baseline: `dependency-inspection-v0.6.0`

## Context

OpenCAD Forge has a validated native FreeCAD read-only backend. The pinned
external `earthtojake/text-to-cad` workflow can generate useful source-first
build123d models and STEP artifacts, but generated Python, native geometry
libraries, output artifacts, and the raw Viewer are outside OpenCAD's trust
boundary.

Generated source is code. STEP is untrusted parser input. STEP exchange does
not preserve or imply native FreeCAD feature history. The evaluated Viewer has
filesystem, mutation-route, Origin, disclosure, network, and cleanup behavior
that OpenCAD cannot accept directly.

## Decision

OpenCAD will keep a separate External CAD Artifact Backend:

1. commit-pinned human-supervised external Agent Skill;
2. future separately contained external generator;
3. staged artifact validation and handoff;
4. optional restricted Viewer only after a separate gate;
5. controlled STEP import only as a mutation milestone.

This ADR authorizes only Phase 1: a strict producer-submission schema, a strict
deterministic schema-validation report, and a one-shot Python 3.11 stdin/stdout
sidecar process. It validates JSON shape only.

Phase 1 does not open or verify artifact bytes, execute source, parse STEP,
issue artifact acceptance or approval, publish/retrieve content, listen on a
socket, start FreeCAD, add MCP/bridge methods, import CAD, or mutate a document.

## Architecture

```text
OpenCAD Forge native FreeCAD backend
    authoritative live document state

External CAD Artifact Backend
    pinned human-supervised CAD Skills workflow
    untrusted source and generated artifacts

Artifact Validation And Handoff Layer
    Phase 1: schema-only one-shot sidecar
    future: artifact-byte broker and isolated STEP parser
    future: evidence, approval, publication, retrieval

Optional Restricted Viewer
    future, independently reviewed

Controlled FreeCAD Import
    future mutation permission, transaction, validation, rollback
```

## Phase Gates

| Phase | Scope | Required gate |
| --- | --- | --- |
| 1 | two exhaustive schemas, canonicalization, deterministic report, one-shot CLI | this ADR and approved ExecPlan |
| 2 | broker-owned bytes and isolated STEP validation | exact Windows intake/parser/runtime/geometry design and review |
| 3 | evidence, approval, immutable publication, retrieval, optional authenticated service | cryptographic lifecycle/API design and review |
| 4 | generated-code worker and restricted Viewer | separate containment and Viewer reviews |
| 5 | controlled FreeCAD import | mutation ADR/ExecPlan and real smoke |

Readiness means Phase 1 only. No later phase inherits authorization.

## Proposed Contract

The record family remains `PROPOSED - NOT PROTOCOL-FROZEN`.

Phase 1 has exactly:

- `ExternalCadProducerSubmission`: untrusted claims;
- `ExternalCadSchemaValidationReport`: syntax/schema result only.

The complete planning authority is the normative specification, JSON Schema
bundle, canonical JSONL, and fixture-digest document under `docs/execplans`.
Every object rejects unknown fields; records are bounded and strict; exact raw
and RFC 8785 canonical bytes are domain-hashed.

`schema-valid` cannot mean path containment, file/hash verification, geometry
validity, provenance verification, license clearance, approval, safe viewing,
importability, or engineering success.

## Ownership

| Layer | Owns | Must not own |
| --- | --- | --- |
| Native FreeCAD backend | authoritative live document state and future permissioned mutations | external source execution |
| Phase 1 schema sidecar | JSON parsing, schema checks, canonical bytes, deterministic report | artifact files, parser, approval, FreeCAD |
| Future artifact validation | byte containment, hashing, isolated geometry facts | source execution or import |
| Future external generator | generated source execution in reviewed containment | bridge token, FreeCAD, artifact approval |
| Future restricted Viewer | read-only rendering of approved immutable artifacts | root switching, mutation, export, network |
| Future import | permissioned transaction and post-import validation | native-history claims |

## Security Consequences

Positive:

- no generated code or artifact parser enters FreeCAD or Phase 1;
- producer and validator authority are structurally distinct;
- a small deterministic contract can be implemented and reviewed first;
- later high-risk boundaries remain blocked rather than under-specified.

Costs:

- Phase 1 alone does not validate an artifact;
- useful handoff requires later broker/parser/evidence work;
- producer hash, size, path, license, provenance, and reproducibility claims
  remain unverified.

## Native History Honesty

External source may remain editable in its own workflow. STEP validity and
FreeCAD import feasibility require later independent checks. Native FreeCAD
feature-history preservation is false unless separately proven. No schema
report may imply that the active FreeCAD document changed.

## Supply-chain Consequences

The exact upstream commit is evaluated from an external checkout and is not a
Phase 1 runtime dependency. Moving installers and aggregate plugins are not
project dependency mechanisms.

Later workers/parsers/Viewers require detached-source builds, exact runtime
inventories, hash locks, SBOMs, license reports, native-library inventories,
poisoning tests, and new review. A clean Git status is not runtime attestation.

## Alternatives Rejected

- vendor upstream plugin into OpenCADBridge;
- execute generated Python in FreeCAD;
- call artifact claims validated after schema parsing;
- design broker/parser/approval cryptography during implementation;
- launch the raw Viewer on operator directories;
- import STEP immediately after generation;
- call geometry exchange native feature history.

## Rollback

Planning rollback removes only planning documents. Future Phase 1 rollback
removes its two external packages, exact inventory verifier, tests, and setup
page. There is no task, listener, VM, store, approval ledger, retained artifact,
FreeCAD document, or database to unwind.

## Decision Gate

This ADR remains Proposed until a fresh independent reviewer records
`READY FOR IMPLEMENTATION`. Adoption authorizes only the schema-only Phase 1
implementation, not production enablement, artifact acceptance, import, or
mutation.
