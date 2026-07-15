# Execution Plans

Use this file for long-horizon work that needs explicit acceptance criteria before implementation.

## ExecPlan Template

```text
Purpose
Current state
Scope
Non-goals
Architecture
Implementation steps
Tests
Failure cases
Security impact
Documentation
Rollback
Acceptance criteria
```

## Phase 0 Acceptance Criteria

- Repository foundation exists.
- Python 3.11 is pinned and managed by `uv`.
- Project-local virtual environment and caches are configured.
- MCP Python SDK is pinned to stable v1 with an upper bound below v2.
- Ruff, pytest, pyright, and pre-commit are configured.
- Placeholder package boundaries exist for MCP server, CAD-IR, validation, state, and FreeCAD add-on work.
- A minimal health-check MCP tool works without FreeCAD.
- Unit tests cover the health-check tool and strict response schema.
- CI runs lint, format check, type check, and tests.
