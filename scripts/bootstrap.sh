#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

export UV_PROJECT_ENVIRONMENT="${REPO_ROOT}/.venv"
export UV_CACHE_DIR="${REPO_ROOT}/.cache/uv"
export PIP_CACHE_DIR="${REPO_ROOT}/.cache/pip"
export NPM_CONFIG_CACHE="${REPO_ROOT}/.cache/npm"
export PRE_COMMIT_HOME="${REPO_ROOT}/.cache/pre-commit"

mkdir -p "${UV_PROJECT_ENVIRONMENT}" "${UV_CACHE_DIR}" "${PIP_CACHE_DIR}" "${NPM_CONFIG_CACHE}" "${PRE_COMMIT_HOME}"

cd "${REPO_ROOT}"

if command -v uv >/dev/null 2>&1; then
    uv python install 3.11
    uv python pin 3.11
    uv sync --all-groups
    echo "OpenCAD Forge local environment is ready."
    echo "Virtual environment: ${UV_PROJECT_ENVIRONMENT}"
else
    echo "Error: 'uv' is not installed. Install uv from https://astral.sh/uv" >&2
    exit 1
fi
