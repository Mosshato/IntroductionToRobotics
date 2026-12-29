"""What each kind of module must be able to do.

The rest of the program only depends on these classes, so an implementation
(simulator or fake robot, webcam or video, Gemini or offline plan) can be
replaced without touching other modules.
"""

from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from concurrent.futures import Future
from enum import Enum, auto

from nao_coach.core.types import (
    EyeColor, JointAngles, JointLimits, Keyframe, MotionResult, Observation,
    PlannedExercise,
)


class Urgency(Enum):
    LOW = auto()  # skip it if something else is being said
    NORMAL = auto()  # say it after what is being said
    HIGH = auto()  # say it now and drop the rest


class RobotController(ABC):
    """NAO's body. No method waits for a movement to finish."""

    @abstractmethod
    def connect(self) -> None:
        """Connect and check the robot. Raises RobotError with a clear message."""

    @property
    @abstractmethod
    def limits(self) -> Mapping[str, JointLimits]:
        """Joint limits, read from the robot."""

    @property
    @abstractmethod
    def positions(self) -> JointAngles:
        """The latest measured joint angles."""

    @abstractmethod
    def play(self, keyframes: Sequence[Keyframe]) -> "Future[MotionResult]":
        """Start a movement. Raises ValueError if a pose is outside the limits."""

    @abstractmethod
    def set_eyes(self, color: EyeColor) -> None:
        """Change the eye colour, also during a movement."""

    @abstractmethod
    def stop(self) -> None:
        """Stop moving and hold the current pose. Cancels waiting movements."""

    @abstractmethod
    def reset(self) -> None:
        """Put NAO back on its feet after it lost its balance. Otherwise do nothing."""

    @abstractmethod
    def close(self) -> None:
        """Stop and disconnect."""


class PoseSource(ABC):
    """Webcam or recorded video, turned into body angles in its own threads."""

    @abstractmethod
    def start(self) -> None: ...

    @abstractmethod
    def latest(self) -> Observation | None:
        """The newest observation, or None if there is no new one. Never waits."""

    @abstractmethod
    def close(self) -> None: ...

    # Only a recording needs these. It shows a still image until a set starts.

    def restart(self) -> None:
        """Play from the beginning."""

    def hold(self) -> None:
        """Freeze on the current frame."""

    def resume(self) -> None:
        """Continue after hold()."""


class Sensor(ABC):
    """A simulated sensor or its substitute."""

    @abstractmethod
    def read(self) -> float:
        """The latest value."""


class Speaker(ABC):
    @abstractmethod
    def say(self, text: str, urgency: Urgency = Urgency.NORMAL) -> None:
        """Speak without blocking."""

    def close(self) -> None:
        """Stop speaking."""


class Planner(ABC):
    @abstractmethod
    def create_plan(self, profile: Mapping, history: Sequence[Mapping]) -> list[PlannedExercise]:
        """Create a workout plan. Runs outside the main loop."""


class MusicProvider(ABC):
    @abstractmethod
    def play(self) -> None: ...

    @abstractmethod
    def pause(self) -> None: ...

    @abstractmethod
    def next(self) -> None: ...

    @abstractmethod
    def set_volume(self, volume: float) -> None:
        """Set the volume, from 0 to 1."""
