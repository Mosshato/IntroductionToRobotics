"""Events, and the bus that carries them between modules.

Any thread may publish. Handlers run only in the main loop, inside dispatch(),
so they never need locks. Urgent events (stop) overtake all waiting ones.
"""

import itertools
import queue
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum, auto

from nao_coach.core.state_machine import State
from nao_coach.core.types import MotionResult, Observation


class Command(Enum):
    """What the user can ask for, by voice or by button."""

    BEGIN = auto()
    NEXT = auto()
    PAUSE = auto()
    STOP = auto()
    RESET = auto()
    SHOW_AGAIN = auto()  # replay the demonstration
    PAIN = auto()  # the user feels pain: end the session


@dataclass(frozen=True)
class CommandGiven:
    command: Command

    @property
    def urgent(self) -> bool:
        return self.command in (Command.STOP, Command.PAIN)


@dataclass(frozen=True)
class StateChanged:
    old: State
    new: State


@dataclass(frozen=True)
class DemoFinished:
    result: MotionResult


@dataclass(frozen=True)
class RobotFailed:
    message: str
    urgent = True


@dataclass(frozen=True)
class BalanceLost:
    """NAO is falling or has fallen. It has already stopped its movement."""

    reason: str
    urgent = True


@dataclass(frozen=True)
class ExerciseChosen:
    """The user picked an exercise in the window."""

    name: str


@dataclass(frozen=True, eq=False)
class BodySeen:
    """A new frame was analysed."""

    observation: Observation


@dataclass(frozen=True)
class CameraFailed:
    message: str
    urgent = True


@dataclass(frozen=True)
class Progress:
    """Everything the screen shows besides the video."""

    state: State
    exercise: str = ""
    set_number: int = 0
    sets: int = 0
    reps: int = 0  # correct ones
    attempts: int = 0
    target_reps: int = 0
    message: str = ""
    level: str = "info"  # info, good, warning or problem
    angles: tuple[str, ...] = ()  # the body angles that matter now


class EventBus:
    def __init__(self):
        self._queue = queue.PriorityQueue()
        self._order = itertools.count()
        self._handlers = defaultdict(list)

    def subscribe(self, event_type: type, handler: Callable) -> None:
        self._handlers[event_type].append(handler)

    def publish(self, event) -> None:
        priority = 0 if getattr(event, "urgent", False) else 1
        self._queue.put((priority, next(self._order), event))

    def dispatch(self, wait: float = 0) -> int:
        """Handle all waiting events. Wait up to `wait` seconds for the first."""
        handled = 0
        while True:
            try:
                _, _, event = self._queue.get(block=wait > 0, timeout=wait or None)
            except queue.Empty:
                return handled
            wait = 0
            for handler in self._handlers[type(event)]:
                handler(event)
            handled += 1
