"""Data shared between modules. All angles are in degrees."""

from collections.abc import Mapping
from dataclasses import dataclass

JointAngles = Mapping[str, float]  # NAO joint name -> angle
BodyAngles = Mapping[str, float]  # human angle name -> angle; absent if not seen


class RobotError(RuntimeError):
    """The robot or its simulator cannot continue. The message is for the user."""


@dataclass(frozen=True)
class JointLimits:
    low: float
    high: float

    def clamp(self, angle: float) -> float:
        return min(max(angle, self.low), self.high)


@dataclass(frozen=True)
class Keyframe:
    """A robot pose and the time to reach it. Joints not named keep their angle."""

    joints: JointAngles
    seconds: float

    def __post_init__(self):
        if self.seconds <= 0:
            raise ValueError("a keyframe needs a positive duration")


@dataclass(frozen=True)
class MotionResult:
    completed: bool  # False if the motion was stopped
    largest_lag: float  # behind the command, while moving
    settled: bool  # the joints stood still after every keyframe
    settled_error: float  # largest error once settled
    worst_joint: str
    within_tolerance: bool


@dataclass(frozen=True)
class PlannedExercise:
    exercise: str  # name in the registry
    sets: int
    reps: int
    rest_seconds: int
    reason: str
