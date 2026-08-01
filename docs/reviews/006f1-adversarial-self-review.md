# 006F.1 Adversarial Self-Review

Review scope: every changed production, CLI, setup, installer-foundation, packaging, runtime-helper,
test, schema, and documentation file. The review searched for shell injection, arbitrary execution,
unbounded traversal/output, reparse escape, path/case collision, archive traversal, credential or
environment disclosure, raw tracebacks, mutable diagnostics, false healthy results, source/version
confusion, nondeterminism, stdout contamination, and public-tool drift.

## Findings and repairs

| Severity | Issue and reproduction | Root cause | Repair | Regression evidence | Status |
| --- | --- | --- | --- | --- | --- |
| High | The inherited runtime controller launched FreeCAD and waited for a person to click Start/Stop Bridge; it also used the normal profile and did not own complete cleanup. | Runtime evidence was adapted from the earlier manual smoke gate instead of the 006F.1 autonomous policy. | Added a disposable-profile hidden controller and GUI-thread bootstrap that call the same internal lifecycle service as the workbench, use an ephemeral credential/port, stop and quit, remove the profile, and target only the owned PID on failure. | `test_autonomous_runtime_controller_uses_shared_lifecycle_and_owned_cleanup`; `bridge-running.json`; `cleanup.json`. | Fixed |
| High | Archive validation accepted Windows device names, forbidden characters, control characters, and trailing-dot/space aliases. | The ZIP validator duplicated only part of the canonical installer path policy. | Route every archive member through `validate_relative_path` before collision checks. | Parameterized archive-name adversarial cases in `test_alpha_bundle.py`. | Fixed |
| High | Bundle staging compared against `uv`'s output-directory `.gitignore`, and doctor could accept a strict-looking but incomplete component subset. | Build-tool housekeeping was mixed with release artifacts, while doctor validated records individually without enforcing the canonical inventory. | Compare only the one wheel and one sdist; require the exact 45-component alpha inventory and exact checksum catalogue in doctor. | Double-build bundle test plus incomplete-manifest rejection. | Fixed |
| High | A bundle built after tests contained compiled cache files with local absolute source paths. Decode the staged payload or inspect for `.pyc`. | Hatch wheel collection and add-on `copytree` did not explicitly exclude caches. | Exclude `__pycache__`, `.pyc`, and `.pyo` from Hatch and add-on staging; scan bundle content. | `test_real_alpha_bundle_inventory_hashes_security_and_reproducibility`; `test_staged_addon_imports_without_repo_pythonpath`; `test_distribution_packaging`. | Fixed |
| High | With no credential, any process listening on the configured port could be reported as consistent with OpenCADBridge. | Doctor skipped a protocol probe when a credential was unavailable. | Send one fixed non-secret read-only handshake credential; only an authentication error identifies the expected protocol, while malformed/unrelated listeners fail. | Controlled `isolated_port_conflict` and `credential_unavailable` runtime evidence. | Fixed |
| Medium | FreeCAD and MCP probe subprocesses inherited unrelated environment secrets. | Default process inheritance was broader than the probes require. | Use explicit environment allowlists; never forward the bridge token to FreeCAD or MCP discovery probes. | `test_probe_environment_uses_allowlist_and_drops_credentials`; bridge evidence secret scans. | Fixed |
| Medium | Alignment accepted a valid bundle version without comparing its source commit to the current repository commit. | Version-only comparison omitted a source identity edge. | Safely read bounded Git HEAD metadata and fail a bundle source-commit mismatch. | `test_bundle_source_commit_mismatch_fails_alignment`. | Fixed |
| Medium | The public check catalogue omitted `freecad.runtime`, `addon.integrity`, `bridge.version`, and `mcp.startup`, collapsing distinct failures. | Initial implementation optimized for fewer checks instead of the required closed-world contract. | Freeze all 19 required check IDs and split their status/error logic. | Catalogue, schema, doctor, stopped, and running evidence tests. | Fixed |
| Medium | A renamed arbitrary executable could reach the fixed FreeCAD probe after filename checks alone. | Candidate discovery did not statically validate PE architecture or product identity. | Require a bounded regular non-reparse x86_64 PE with a static FreeCAD marker before execution. | Synthetic spoof/x64-marker tests and real FreeCADCmd identity gate. | Fixed |
| Medium | Add-on source parity covered only the top-level files and protocol version module. | The required inventory was narrower than staged packaging. | Freeze and hash all 32 staged add-on/protocol files and reject unexpected Python modules. | Add-on integrity tests and real stopped/running doctor evidence. | Fixed |
| Medium | Archive validation allowed raw `.` segments because `PurePosixPath` normalized them before checking. | Validation inspected normalized rather than raw segments. | Reject empty, `.`, and `..` raw segments before normalization. | `test_archive_name_validation_rejects_unsafe_or_colliding_names`. | Fixed |
| Medium | A reparse output target could reach recursive release cleanup if only `Path.is_symlink()` was checked. | Windows junction/reparse attributes were not included in the destructive-target guard. | Reject both symbolic links and `FILE_ATTRIBUTE_REPARSE_POINT` before replacement. | `test_bundle_builder_refuses_reparse_output_root`. | Fixed |
| Medium | The bundle reproducibility test failed after the milestone commit because it hard-coded dirty, untagged Git provenance. | Pre-commit runs had hidden the assumption by always providing a dirty worktree. | Compare the generated manifest with the builder's current Git provenance, covering clean, dirty, untagged, and tagged states. | `test_real_alpha_bundle_inventory_hashes_security_and_reproducibility`; clean post-commit release gate. | Fixed |
| Low | Editable install detection depended on whitespace in `direct_url.json`. | String matching was not a metadata parse. | Parse JSON and read `dir_info.editable` as a boolean. | Real stopped-bridge evidence reports `editable=true`; `test_editable_install_is_warning_not_mismatch`. | Fixed |
| Low | Internal CLI failures outside a small exception tuple could emit a raw traceback. | Catch boundary was narrower than the public failure contract. | Catch `Exception`, emit a stable error object in JSON mode, and keep details out of output. | `test_cli_internal_error_json_is_sanitized`. | Fixed |

No critical or high issue remains. No fix added a public MCP tool, bridge method, repair command,
arbitrary command field, CAD operation, or filesystem mutation to doctor.

## Independent reread result

- All subprocesses use `shell=False`, bounded vectors, timeouts, output limits, and sanitized
  failures. Bandit medium/high gate passes; low no-shell calls are explicitly reviewed.
- FreeCAD discovery reads only explicit/configured metadata, one strict stored config, three
  bounded registry roots, bounded standard directories, and PATH. There is no drive-wide
  recursion. Only statically identified x86_64 FreeCADCmd candidates execute the fixed probe.
- Discovered add-on Python is never imported. Traversal is bounded and reparse-aware.
- Bridge traffic is loopback-only and limited to the existing typed `bridge.handshake` method.
- MCP subprocess discovery returns the exact frozen five-tool catalogue and clean shutdown.
- Doctor has no write, repair, install, delete, rename, registry, PATH, preference, telemetry, or
  upload code path.
- Bundle creation is the only production release write path; targets are constrained beneath
  explicit `release/`, and archive inventory/security/double-build checks pass. Runtime evidence
  writes only to disposable temporary roots and the reviewed evidence directory.
- The only recursive removals are pre-existing add-on staging replacement and validated release
  target replacement. Neither is reachable from `cadforge doctor`.
- Source and test searches found no `shell=True`, remote bridge, token logging, CAD mutation, new
  MCP registration, or external-CAD content in the 006F.1 release inventory.
