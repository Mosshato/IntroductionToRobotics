"""One file per exercise. See docs/adding_an_exercise.md."""

from nao_coach.core.types import Keyframe
from nao_coach.exercises._registry import load_exercises, register_exercise
from nao_coach.exercises._spec import (
    ExerciseSpec, FormRule, IncompleteRep, RepThresholds,
)

__all__ = [
    "ExerciseSpec", "FormRule", "IncompleteRep", "Keyframe", "RepThresholds",
    "load_exercises", "register_exercise",
]
