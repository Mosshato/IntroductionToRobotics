"""What an exercise file has to describe. All angles are in degrees."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

from nao_coach.core.types import BodyAngles, JointAngles, Keyframe


@dataclass(frozen=True)
class RepThresholds:
    """A repetition counts when the signal rises to `top` and then falls to
    `bottom`. The gap between them (hysteresis) keeps noise from counting."""

    bottom: float
    top: float

    def __post_init__(self):
        if self.bottom >= self.top:
            raise ValueError("bottom must be below top")


@dataclass(frozen=True)
class FormRule:
    """A mistake: when `is_wrong` holds for several frames, say `message`."""

    name: str
    is_wrong: Callable[[BodyAngles], bool]
    message: str
    priority: int  # 1 is the most important


@dataclass(frozen=True)
class ExerciseSpec:
    display_name: str
    camera_view: Literal["front", "side"]

    # The human: what the user should do.
    rep_signal: Callable[[BodyAngles], float]  # must grow with the effort
    rep_thresholds: RepThresholds
    target_angle: float  # how far the signal should go
    form_rules: Sequence[FormRule]

    # The robot: how NAO shows it. Write the ideal movement; joint limits are
    # applied later, and the user is told if NAO cannot reach target_angle.
    robot_keyframes: Sequence[Keyframe]
    robot_signal: Callable[[JointAngles], float]  # rep_signal, for a NAO pose

    def __post_init__(self):
        if self.camera_view not in ("front", "side"):
            raise ValueError(f"unknown camera view: {self.camera_view}")
        if not self.robot_keyframes:
            raise ValueError("an exercise needs at least one robot keyframe")
        if self.target_angle < self.rep_thresholds.top:
            raise ValueError("target_angle must not be below the top threshold")
