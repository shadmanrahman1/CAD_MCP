# Dependency Notes

## Production

| Dependency | Reason |
| --- | --- |
| `mcp>=1,<2` | Provides the Python MCP server framework. The upper bound avoids adopting a future v2 line before explicit review. |
| `pydantic>=2.10,<3` | Provides strict runtime schemas for MCP payloads and internal contracts. |

## Development

| Dependency | Reason |
| --- | --- |
| `bandit[toml]` | Security scanning for Python code. |
| `cryptography` | Development-only security floor for the `pip-audit`/PyJWT dependency path; pinned above the fix for `PYSEC-2026-3552`. |
| `pip-audit` | Python dependency vulnerability checks. |
| `pre-commit` | Local hook runner. |
| `pyright` | Static type checking. |
| `pytest` | Unit and contract tests. |
| `ruff` | Linting and formatting. |
| `hatchling` | Build backend declared in `pyproject.toml`. |
