"""A robot whose connection belongs to one thread.

Other threads only add movements to a queue. A subclass provides _open,
_exchange and _close, which are called from the robot's own thread only.
"""

import logging
import queue
import threading
from abc import abstractmethod
from collections.abc import Callable, Sequence
from concurrent.futures import Future
from dataclasses import dataclass, field

from nao_coach.core.interfaces import RobotController
from nao_coach.core.types import (
    EyeColor, JointAngles, JointLimits, Keyframe, MotionResult, RobotError,
)
from nao_coach.robot.motion import Tolerances, play_keyframes

log = logging.getLogger(__name__)

# CoppeliaSim drops a client after about 10 s of silence, so an idle robot is
# read regularly. This also notices a blocked simulator early.
HEARTBEAT_SECONDS = 2
LIMIT_MARGIN = 0.01  # rounding, in degrees
_WAKE_UP = object()  # makes an idle robot thread look at the eyes


@dataclass
class _Movement:
    keyframes: Sequence[Keyframe]
    future: Future = field(default_factory=Future)
    cancelled: threading.Event = field(default_factory=threading.Event)


class ThreadedRobot(RobotController):
    def __init__(self, tolerances: Tolerances,
                 on_failure: Callable[[RobotError], None] = lambda error: None):
        self._tolerances = tolerances
        self._on_failure = on_failure
        self._queue: queue.Queue = queue.Queue()  # _Movement, _WAKE_UP or None
        self._lock = threading.Lock()  # guards _pending and _failure
        self._pending: list[_Movement] = []
        self._failure: RobotError | None = RobotError("The robot is not connected.")
        self._limits: dict[str, JointLimits] = {}
        self._positions: JointAngles = {}
        self._targets: JointAngles = {}
        self._wanted_eyes = self._shown_eyes = EyeColor.NEUTRAL
        self._thread: threading.Thread | None = None

    # Called from the robot's thread only.

    @abstractmethod
    def _open(self) -> dict[str, JointLimits]:
        """Connect, check the robot and return its limits."""

    @abstractmethod
    def _exchange(self, targets: JointAngles) -> tuple[float, JointAngles]:
        """Send targets and return the robot's time and all joint angles."""

    @abstractmethod
    def _show_eyes(self, color: EyeColor) -> None: ...

    @abstractmethod
    def _close(self, failure: RobotError | None) -> None:
        """Disconnect. `failure` is set if the connection was lost."""

    # The public interface, for any thread.

    def connect(self) -> None:
        if self._thread:
            raise RuntimeError("connect() can only be called once")
        ready: Future[None] = Future()
        self._thread = threading.Thread(target=self._run, args=(ready,),
                                        name="robot", daemon=True)
        self._thread.start()
        ready.result()

    @property
    def limits(self):
        return self._limits

    @property
    def positions(self):
        return self._positions

    def play(self, keyframes):
        movement = _Movement(tuple(keyframes))
        with self._lock:
            if self._failure:
                raise self._failure
            for keyframe in movement.keyframes:
                self._check(keyframe)
            self._pending.append(movement)
            self._queue.put(movement)
        return movement.future

    def set_eyes(self, color):
        if color is not self._wanted_eyes:
            self._wanted_eyes = color
            self._queue.put(_WAKE_UP)

    def stop(self):
        with self._lock:
            for movement in self._pending:
                movement.cancelled.set()

    def close(self):
        self.stop()
        self._queue.put(None)
        if self._thread:
            self._thread.join(timeout=30)

    def _check(self, keyframe):
        for joint, angle in keyframe.joints.items():
            if joint not in self._limits:
                raise ValueError(f"NAO has no joint called {joint!r}")
            limit = self._limits[joint]
            if not limit.low - LIMIT_MARGIN <= angle <= limit.high + LIMIT_MARGIN:
                raise ValueError(f"{joint} cannot reach {angle:g} degrees "
                                 f"({limit.low:.1f} to {limit.high:.1f})")

    # The robot's thread.

    def _run(self, ready: Future):
        failure = None
        try:
            self._limits = self._open()
            self._read({})
            self._targets = dict(self._positions)
            with self._lock:
                self._failure = None
            ready.set_result(None)
            self._serve()
        except Exception as error:
            failure = error if isinstance(error, RobotError) else RobotError(
                f"Unexpected robot error: {error}")
            if failure is not error:
                log.exception("unexpected error in the robot thread")
        finally:
            with self._lock:
                self._failure = failure or RobotError("The robot is disconnected.")
                pending, self._pending = self._pending, []
            try:
                self._close(failure)
            except Exception:
                log.exception("could not disconnect cleanly")
            for movement in pending:
                movement.future.set_exception(self._failure)
            if not ready.done():
                ready.set_exception(self._failure)
            elif failure:
                self._on_failure(failure)

    def _serve(self):
        while True:
            try:
                movement = self._queue.get(timeout=HEARTBEAT_SECONDS)
            except queue.Empty:
                self._read({})
                continue
            if movement is None:
                return
            if movement is _WAKE_UP:
                self._read({})
                continue
            result = play_keyframes(self._read, movement.keyframes, self._targets,
                                    self._tolerances, movement.cancelled.is_set)
            if not result.completed:  # stopped: hold the pose reached so far
                self._read({joint: self._limits[joint].clamp(angle)
                            for joint, angle in self._positions.items()})
            with self._lock:
                self._pending.remove(movement)
            movement.future.set_result(result)

    def _read(self, targets):
        eyes = self._wanted_eyes
        if eyes is not self._shown_eyes:
            self._show_eyes(eyes)
            self._shown_eyes = eyes
        now, self._positions = self._exchange(targets)
        self._targets = {**self._targets, **targets}
        return now, self._positions
