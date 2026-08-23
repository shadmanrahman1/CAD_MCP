# 006G targeted object property inspection - runtime fix review 02

## Scope and disposition

This is a fresh focused independent review of the second real-runtime failure
remediation. I inspected the sanitized failure and cleanup evidence, the native
fixture construction change, and the setup-process regression. I did not run
FreeCAD and did not modify production code or tests.

No blocking, high, medium, or low finding remains in the reviewed scope. The
remediation replaces the failed two-step document creation plus body insertion
with the native body-owned construction path for the sketch and pad. It is
confined to smoke-fixture setup and does not widen the production inspection or
mutation surface.

## Failure and cleanup evidence

`tests/evidence/targeted-object-inspection/runtime-failure-02.json:1-14`
preserves attempt 2 as failed at `native_fixture_construction` with only the
sanitized `runtime_action_failed` code. It records that the empty-document
fixture had already passed, installed payload parity held before the run, and
no raw exception was persisted.

The failure record and
`tests/evidence/targeted-object-inspection/cleanup.json:1-10` agree that no
bridge listener, FreeCAD process, disposable profile, or token remained and
that installed payload parity was retained. Cleanup correctly remains
`passed=false` because the runtime attempt itself failed; it does not present a
failed smoke as successful evidence.

## Native FreeCAD construction assessment

`scripts/freecad_006g_runtime_bootstrap.py:103-138` creates the Body with the
native document factory and then creates both contained objects through the
Body:

- `body.newObject("Sketcher::SketchObject", "Sketch")`; and
- `body.newObject("PartDesign::Pad", "Pad")`.

This is the native Part Design route, not an emulation. FreeCAD's own
profile-based feature command creates `PartDesign::<feature>` through the
active Body's `newObject(...)` API, then resolves the resulting document object
and assigns its profile. FreeCAD's Body contract allows sketches and objects
derived from `PartDesign::Feature`, and inserts them into the Body. See the
[FreeCAD Part Design command source](https://github.com/FreeCAD/FreeCAD/blob/main/src/Mod/PartDesign/Gui/Command.cpp#L3717-L3779)
and [Body API documentation](https://freecad.github.io/SourceDoc/dd/db8/classPartDesign_1_1Body.html#details).

The fixture passes the exact registered native type strings to FreeCAD's
factory. It does not assign `TypeId`, install a `Proxy`, call `addProperty`, or
construct a Python feature. Consequently the returned objects are genuine
`Sketcher::SketchObject` and `PartDesign::Pad` instances whose `TypeId` and
built-in property metadata come from FreeCAD. The pad setup assigns only the
native `Profile`, `Length`, `Midplane`, and `Reversed` properties at
`scripts/freecad_006g_runtime_bootstrap.py:130-133`, then performs the explicit
fixture-setup recompute at line 138.

## Scope and non-mutation boundary

All construction and recompute calls are inside `_populate_fixtures`, an
explicit GUI-thread smoke setup action. The targeted inspection adapter is not
changed and remains recompute-free. No fixture helper is imported into the
bridge operation, registry, protocol, or public MCP layers. This remediation
therefore mutates only the disposable test document while establishing native
fixtures; it adds no production mutation capability and makes no synthetic
type or property observable through the product.

## Regression assessment

`tests/test_setup_process.py:99-126` freezes the corrected construction route
by requiring the exact Body `newObject` calls for both Sketch and Pad. The same
regression retains the empty/populate action split, explicit setup recompute,
reviewed modified-state reader, installed-payload parity, hidden owned process,
credential non-disclosure, and cleanup invariants. It also directly forbids
`document.recompute()` in the production targeted inspection adapter. This is
sufficient focused regression coverage for the remediation.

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
  `--allow-pending`: PASS.

The remediation uses FreeCAD's native Body-owned creation route, yields genuine
reviewed TypeIds and built-in properties, and remains isolated to disposable
fixture setup. It is ready for the controlled real-FreeCAD rerun.

READY FOR REAL GUI SMOKE
