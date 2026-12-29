"""What an exercise file has to describe. All angles are in degrees."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

from nao_coach.core.types import BodyAngles, JointAngles, Keyframe


@dataclass(frozen=True)
class RepThresholds:
    """How the rep signal is turned into repetitions.

    A repetition starts below `bottom`, must reach `top`, and is counted when
    the signal is back at `bottom`. The gap between the two (hysteresis) keeps
    noise from counting. A movement that passes `attempt` but turns back before
    `top` is an incomplete repetition: it is not counted, but corrected.
    """

    bottom: float
    attempt: float
    top: float

    def __post_init__(self):
        if not self.bottom < self.attempt < self.top:
            raise ValueError("thresholds must grow: bottom < attempt < top")


@dataclass(frozen=True)
class FormRule:
    """A mistake: when `is_wrong` holds for several frames, say `message`."""

    name: str
    is_wrong: Callable[[BodyAngles], bool]
    message: str
    priority: int  # 1 is the most important


@dataclass(frozen=True)
class IncompleteRep:
    """What to say after a repetition that turned back too early."""

    message: str
    priority: int


@dataclass(frozen=True)
class ExerciseSpec:
    display_name: str
    camera_view: Literal["front", "side"]

    # The human: what the user should do.
    needs: Sequence[str]  # body angles that must be visible to judge anything
    rep_signal: Callable[[BodyAngles], float]  # must grow with the effort
    rep_thresholds: RepThresholds
    target_angle: float  # how far the signal should go
    form_rules: Sequence[FormRule]
    incomplete_rep: IncompleteRep

    # The robot: how NAO shows it. Write the ideal movement; joint limits are
    # applied later, and the user is told if NAO cannot reach target_angle.
    robot_keyframes: Sequence[Keyframe]
    robot_signal: Callable[[JointAngles], float]  # rep_signal, for a NAO pose

    def __post_init__(self):
        if self.camera_view not in ("front", "side"):
            raise ValueError(f"unknown camera view: {self.camera_view}")
        if not self.needs:
            raise ValueError("an exercise needs at least one body angle")
        if not self.robot_keyframes:
            raise ValueError("an exercise needs at least one robot keyframe")
        if self.target_angle < self.rep_thresholds.top:
            raise ValueError("target_angle must not be below the top threshold")
