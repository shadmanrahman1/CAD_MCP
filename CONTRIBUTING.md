# Contributing

OpenCAD Forge is starting with a small, verification-first core.

## Local Setup
Run the Windows bootstrap script from the repository root:

```powershell
.\scripts\bootstrap.ps1
```

That script keeps the virtual environment and package caches under the repository:

- `.venv`
- `.cache/uv`
- `.cache/pip`
- `.cache/npm`
- `.cache/pre-commit`

## Checks

```powershell
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run pytest
```

## Change Rules
- Keep MCP transport, CAD-domain logic, and FreeCAD adapter code separated.
- Avoid production dependencies unless the reason is documented in `docs/dependencies.md`.
- Add tests for every user-visible behavior.
- Do not add arbitrary Python execution tools.
