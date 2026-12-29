"""Finds the exercises. Files whose name starts with "_" are not exercises."""

import importlib
import pkgutil
from collections.abc import Callable

from nao_coach.exercises._spec import ExerciseSpec

_registry: dict[str, ExerciseSpec] = {}


def register_exercise(name: str):
    """Register the exercise described by the decorated function."""

    def decorator(function: Callable[[], ExerciseSpec]):
        if name in _registry:
            raise ValueError(f"two exercises are called {name!r}")
        spec = function()
        if not isinstance(spec, ExerciseSpec):
            raise TypeError(f"exercise {name!r} must return an ExerciseSpec")
        _registry[name] = spec
        return function

    return decorator


def load_exercises() -> dict[str, ExerciseSpec]:
    """Import every file in this folder and return the exercises by name."""
    package = importlib.import_module("nao_coach.exercises")
    for module in pkgutil.iter_modules(package.__path__):
        if not module.name.startswith("_"):
            importlib.import_module(f"{package.__name__}.{module.name}")
    return dict(sorted(_registry.items()))
