"""CADForge generation recipes: deterministic DesignSpec-to-source builders."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from opencad_designspec.spec import DesignSpec

from opencad_generation.errors import GenerationError, GenerationErrorCode


@dataclass(frozen=True)
class Recipe:
    recipe_id: str
    families: frozenset[str]
    build_source: Callable[[DesignSpec, dict[str, float]], str]
    version: str = "0.1"
    description: str = ""
    license: str = "MIT"
    origin: dict[str, str] = field(default_factory=dict)
    assembly_target: str = ""
    parts: tuple[str, ...] = ()
    parts_for: Callable[[dict[str, float]], tuple[str, ...]] | None = None
    volume_of: Callable[[dict[str, float]], float] | None = None
    kind: str = "part"
    assembly_metadata_of: Callable[[dict[str, float]], dict] | None = None

    @property
    def catalog_id(self) -> str:
        return f"{self.recipe_id.split('/')[0]}@{self.version}"

    def observable_parts(self, values: dict[str, float]) -> tuple[str, ...]:
        if self.parts_for is not None:
            return self.parts_for(values)
        return self.parts


_REGISTRY: dict[str, Recipe] = {}


def register(recipe: Recipe) -> None:
    _REGISTRY[recipe.recipe_id] = recipe


def select(spec: DesignSpec) -> Recipe:
    for recipe in sorted(_REGISTRY.values(), key=lambda item: item.recipe_id):
        if spec.family in recipe.families:
            return recipe
    raise GenerationError(
        GenerationErrorCode.RECIPE_NOT_FOUND,
        f"no registered recipe supports family {spec.family!r}",
    )


def registered_ids() -> tuple[str, ...]:
    return tuple(sorted(_REGISTRY))


def catalog() -> tuple[dict[str, str], ...]:
    """Deterministically ordered internal recipe discovery entries."""
    entries: list[dict[str, str]] = []
    for recipe in sorted(_REGISTRY.values(), key=lambda item: item.recipe_id):
        entries.append(
            {
                "recipe_id": recipe.recipe_id,
                "version": recipe.version,
                "families": ",".join(sorted(recipe.families)),
                "description": recipe.description,
                "license": recipe.license,
                "origin": json_origin(recipe.origin),
            }
        )
    return tuple(entries)


def json_origin(origin: dict[str, str]) -> str:
    if not origin:
        return "native"
    import json

    return json.dumps(origin, ensure_ascii=True, sort_keys=True)


for _recipe_module in (
    "table",
    "bracket",
    "spacer_adapter",
    "mounting_plate",
    "flange",
    "pulley",
    "device_stand",
    "electronics_enclosure",
    "phone_case",
    "table_assembly",
    "enclosure_lid",
    "shaft_pulley",
    "fan_assembly",
    "cyberdeck_enclosure",
):
    import importlib

    _module = importlib.import_module(f"opencad_generation.recipes.{_recipe_module}")
    assert _module.RECIPE_ID
