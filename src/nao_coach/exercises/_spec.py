"""What an exercise file has to describe. All angles are in degrees."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

from nao_coach.core.types import BodyAngles, JointAngles, Keyframe


@dataclass(frozen=True)
class RepThresholds:
    """How the rep signals are turned into repetitions.

    A repetition starts when any signal rises above `bottom` and ends when all
    are back. In between, all must be above `top` together. The gap between the
    two (hysteresis) keeps noise from counting. If only `attempt` was passed, it
    is an incomplete repetition; below that, it was no attempt at all.
    """

    bottom: float
    attempt: float
    top: float

    def __post_init__(self):
        if not self.bottom < self.attempt < self.top:
            raise ValueError("thresholds must grow: bottom < attempt < top")


@dataclass(frozen=True)
class FormRule:
    """A mistake: when `is_wrong` holds for several frames, say `message`.

    `is_wrong` should be false in the parts of the movement where the rule makes
    no sense. A repetition with the mistake does not count, unless
    `invalidates_rep` is False. Then NAO only corrects it.
    """

    name: str
    is_wrong: Callable[[BodyAngles], bool]
    message: str  # also said as "Not counted: <message>"
    priority: int  # 1 is the most important
    invalidates_rep: bool = True


@dataclass(frozen=True)
class IncompleteRep:
    """What to say if a movement turned back too early. It never counts."""

    message: str
    priority: int


@dataclass(frozen=True)
class ExerciseSpec:
    display_name: str
    camera_view: Literal["front", "side"]

    # The human: what the user should do.
    needs: Sequence[str]  # body angles that must be visible to judge anything
    # One value per arm or leg that must do the work; must grow with the effort.
    rep_signals: Callable[[BodyAngles], Sequence[float]]
    rep_thresholds: RepThresholds
    target_angle: float  # how far the signals should go
    form_rules: Sequence[FormRule]
    incomplete_rep: IncompleteRep

    # The robot: how NAO shows it. Write the ideal movement; joint limits are
    # applied later, and the user is told if NAO cannot reach target_angle.
    robot_keyframes: Sequence[Keyframe]
    robot_signal: Callable[[JointAngles], float]  # same scale, for a NAO pose

    start_position: str = "your arms down"  # completes "Start with ..."
    # If given, going up again without returning to the bottom is a mistake.
    incomplete_return: IncompleteRep | None = None

    def __post_init__(self):
        if self.camera_view not in ("front", "side"):
            raise ValueError(f"unknown camera view: {self.camera_view}")
        if not self.needs:
            raise ValueError("an exercise needs at least one body angle")
        if not self.robot_keyframes:
            raise ValueError("an exercise needs at least one robot keyframe")
        if self.target_angle < self.rep_thresholds.top:
            raise ValueError("target_angle must not be below the top threshold")
