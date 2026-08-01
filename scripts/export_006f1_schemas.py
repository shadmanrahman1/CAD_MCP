"""Export deterministic 006F.1 public JSON schemas from strict Pydantic models."""

from __future__ import annotations

import json
from pathlib import Path

from opencad_mcp.setup.bundle import AlphaBundleManifest
from opencad_mcp.setup.models import DoctorReport

REPOSITORY = Path(__file__).resolve().parents[1]
SCHEMAS = {
    REPOSITORY / "docs" / "contracts" / "006f1-doctor.schema.json": DoctorReport,
    REPOSITORY / "docs" / "contracts" / "006f1-alpha-bundle.schema.json": AlphaBundleManifest,
}


def main() -> None:
    for destination, model in SCHEMAS.items():
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(
            json.dumps(model.model_json_schema(by_alias=True), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        print(destination)


if __name__ == "__main__":
    main()
