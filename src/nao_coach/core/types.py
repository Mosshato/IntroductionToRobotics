"""Data shared between modules. All angles are in degrees."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from typing import Any

JointAngles = Mapping[str, float]  # NAO joint name -> angle
BodyAngles = Mapping[str, float]  # human angle name -> angle; absent if not seen


class RobotError(RuntimeError):
    """The robot or its simulator cannot continue. The message is for the user."""


class EyeColor(Enum):
    NEUTRAL = (0.5, 0.5, 0.5)  # the model's own grey
    GREEN = (0.0, 1.0, 0.0)  # good
    YELLOW = (1.0, 0.8, 0.0)  # a mistake to correct
    RED = (1.0, 0.0, 0.0)  # stopped, or cannot see the user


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
    largest_tilt: float = 0.0  # of the torso, estimated from the balance sensors


@dataclass(frozen=True, eq=False)
class Observation:
    """What the camera saw in one frame."""

    time: float  # seconds on the clock of the camera or the recording
    captured_at: float  # time.perf_counter() when the frame arrived, for latency
    angles: BodyAngles  # smoothed; only the ones that are clearly visible
    missing: Mapping[str, tuple[str, ...]]  # other angles -> hidden body parts
    points: Mapping[str, tuple[float, float]]  # visible landmarks, 0 to 1
    image: Any  # the frame as OpenCV delivers it, not mirrored
    pose_ms: float
    # 0 = facing the camera, 90 = left side to the camera, -90 = right side
    turn: float | None = None
    near_side: str | None = None  # "left" or "right" when the user is sideways


@dataclass(frozen=True)
class PlannedExercise:
    exercise: str  # name in the registry
    sets: int
    reps: int
    rest_seconds: int
    reason: str
