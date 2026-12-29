"""One file per exercise. See docs/adding_an_exercise.md."""

from nao_coach.core.types import Keyframe
from nao_coach.exercises._registry import load_exercises, register_exercise
from nao_coach.exercises._spec import ExerciseSpec, FormRule, RepThresholds

__all__ = [
    "ExerciseSpec", "FormRule", "Keyframe", "RepThresholds",
    "load_exercises", "register_exercise",
]
