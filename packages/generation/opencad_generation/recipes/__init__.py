"""CADForge generation recipes: deterministic DesignSpec-to-source builders."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from opencad_designspec.spec import DesignSpec

from opencad_generation.errors import GenerationError, GenerationErrorCode


@dataclass(frozen=True)
class Recipe:
    recipe_id: str
    families: frozenset[str]
    build_source: Callable[[DesignSpec, dict[str, float]], str]


_REGISTRY: dict[str, Recipe] = {}


def register(recipe: Recipe) -> None:
    _REGISTRY[recipe.recipe_id] = recipe


def select(spec: DesignSpec) -> Recipe:
    for recipe in _REGISTRY.values():
        if spec.family in recipe.families:
            return recipe
    raise GenerationError(
        GenerationErrorCode.RECIPE_NOT_FOUND,
        f"no registered recipe supports family {spec.family!r}",
    )


def registered_ids() -> tuple[str, ...]:
    return tuple(sorted(_REGISTRY))
