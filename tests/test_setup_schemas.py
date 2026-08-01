from __future__ import annotations

import json
from pathlib import Path

from opencad_mcp.setup.bundle import AlphaBundleManifest
from opencad_mcp.setup.models import DoctorReport


def test_tracked_schemas_match_strict_runtime_models() -> None:
    repository = Path(__file__).resolve().parents[1]
    expected = {
        repository / "docs" / "contracts" / "006f1-doctor.schema.json": (
            DoctorReport.model_json_schema(by_alias=True)
        ),
        repository / "docs" / "contracts" / "006f1-alpha-bundle.schema.json": (
            AlphaBundleManifest.model_json_schema(by_alias=True)
        ),
    }
    for path, schema in expected.items():
        assert json.loads(path.read_text(encoding="utf-8")) == schema


def test_schema_objects_reject_unknown_fields() -> None:
    doctor_schema = DoctorReport.model_json_schema(by_alias=True)
    bundle_schema = AlphaBundleManifest.model_json_schema(by_alias=True)
    assert doctor_schema["additionalProperties"] is False
    assert bundle_schema["additionalProperties"] is False
