# 006G targeted object property inspection - runtime fix review 03

## Scope and disposition

This is a fresh focused independent review of the third real-runtime failure
diagnosis and remediation. I inspected the updated sanitized failure record,
the bounded native probe observations preserved there, the replacement fixture,
the capture and evidence contracts, the production registry and adapter access
path, the relevant regressions, and the real-FreeCAD runbook. I did not run
FreeCAD and did not modify production code, tests, or evidence.

No blocking, high, medium, or low finding remains in the reviewed scope. The
replacement is a genuine native object that is deliberately outside the exact
inspection registry. It exercises the intended unsupported-type boundary while
retaining a real built-in `Shape` property that the production targeted adapter
must not inspect.

## Failure, probe, and cleanup evidence

`tests/evidence/targeted-object-inspection/runtime-failure-03.json:1-18`
preserves attempt 3 as failed during native fixture construction with the
sanitized `runtime_action_failed` and `app_feature_fixture_unavailable` codes.
It records the bounded FreeCADCmd observations directly: `App::Feature` was not
constructible, `Part::Feature` was constructible, the returned exact TypeId was
`Part::Feature`, and its fixed `Shape` property reported the native
`Part::PropertyPartShape` property TypeId. It contains no exception text,
traceback, local path, object representation, credential, or arbitrary property
value.

The failure record also preserves that the empty-document fixture passed,
installed parity held before the run, and no listener, FreeCAD process,
disposable profile, or token remained afterward. The matching cleanup evidence
continues to mark the overall smoke as failed rather than laundering the failed
attempt into a success.

The one-shot diagnostic fixture probe is absent from `scripts/`; only the
reviewed runtime bootstrap, capture, controller, and user-profile probe remain.
The diagnostic therefore did not become a new shipped or reusable execution
surface.

## Native replacement fixture

`scripts/freecad_006g_runtime_bootstrap.py:103-138` asks FreeCAD's document
factory for `document.addObject("Part::Feature", "Unsupported")`. It does not
assign `TypeId`, install a Python `Proxy`, add a property, synthesize `Shape`, or
copy a property from a supported fixture. The bounded runtime observation of
the resulting exact TypeId and built-in Shape property type supplies the
authoritative native-runtime proof. The object is therefore a concrete native
FreeCAD fixture rather than a fabricated property carrier.

`scripts/capture_006g_targeted_inspection.py:45-53` freezes the fixture's
expected exact TypeId as `Part::Feature`. The capture requires that exact
listing result before inspection, requires the internal unsupported operation
to fail, and requires the public MCP result to be `OPERATION_UNAVAILABLE`
(`scripts/capture_006g_targeted_inspection.py:232-257` and `308-320`). The
evidence validator independently requires `Part::Feature` in the native fixture
matrix and the public unsupported code at
`scripts/validate_targeted_object_inspection_evidence.py:309-326`. This does
not fabricate a property family or reinterpret the object as metadata-only.

## Fail-closed production access path

The registry is an immutable exact-TypeId allowlist. Its only admitted object
types are the six reviewed Box, Cylinder, Pad, Body, Sketch, and Group types
(`apps/freecad_addon/OpenCADBridge/typed_property_registry.py:34-43`), and its
builder rejects every descriptor outside that fixed set
(`apps/freecad_addon/OpenCADBridge/typed_property_registry.py:261-276`). Neither
`Part::Feature` nor `App::Feature` has an alias, base-class, inheritance, or
fallback entry.

The targeted adapter reads only bounded identity metadata (`Name`, `Label`, and
exact `TypeId`) before consulting that registry. When the exact descriptor is
absent, it immediately raises the sanitized `unsupported_object_type` failure
at `apps/freecad_addon/OpenCADBridge/targeted_object_adapter.py:247-265`.
Property iteration starts only after a descriptor exists. Consequently the
native `Part::Feature.Shape` property, despite being present and potentially
large or expensive, cannot reach `getTypeIdOfProperty`, `getPropertyByName`,
shape serialization, topology traversal, or generic reflection through this
operation. The public layer maps this exact internal failure to
`OPERATION_UNAVAILABLE`.

The dangerous-access fake supplies raising `Shape`, `Geometry`, `Placement`,
`ExpressionEngine`, and `OutList` attributes and proves the targeted adapter
does not touch them. Registry regressions additionally assert that
`get_object_type_descriptor("Part::Feature")`,
`get_object_type_descriptor("App::Feature")`, and
`get_object_type_descriptor("App::FeaturePython")` all return `None`, and that
the registry builder rejects an attempted `App::Feature` descriptor
(`tests/test_typed_property_registry.py:86-93` and `134-164`). Thus replacing
the real fixture does not weaken the explicit automated rejection of the
original abstract type.

`tests/test_setup_process.py:99-131` freezes the corrected native factory call,
forbids the failed `App::Feature` construction in the bootstrap, and preserves
the established recompute isolation, installed-payload parity, hidden owned
process, credential non-disclosure, and cleanup guards. The real smoke runbook
now explains the pinned-runtime substitution and still requires exact native
TypeIds, fail-closed unsupported behavior, non-mutation comparison, and strict
post-run validation.

## Independent gate evidence

- `git diff --check`: PASS; only existing LF-to-CRLF working-copy warnings.
- `uv run ruff check .`: PASS.
- `uv run ruff format --check .`: PASS, 123 files already formatted.
- `uv run pyright`: PASS, 0 errors, 0 warnings, 0 informations.
- `uv run bandit -r apps packages scripts -q -ll`: PASS.
- `uv run pip-audit`: PASS; no known vulnerabilities, with the unpublished
  local `opencad-forge 0.8.0` package skipped as documented.
- `uv run pytest -q`: PASS, 759 passed; the only warning was the established
  pytest-cache permission warning.
- Pending targeted-object-inspection evidence validation with
  `--allow-pending`: PASS after the sanitized probe observations were added.

The remediation uses an authoritative, constructible native type to exercise
the exact unsupported boundary, preserves the dangerous Shape-property proof,
and leaves both the static registry and production no-reflection boundary
closed. It is ready for the controlled real-FreeCAD rerun.

READY FOR REAL GUI SMOKE
