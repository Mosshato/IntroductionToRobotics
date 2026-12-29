"""Smooth movement through keyframes, for any robot.

The robot is reached through `exchange(targets)`, which sends joint targets and
returns the robot's time and all measured angles.

The arms always trail the command while moving, so that lag is only reported.
Accuracy is judged after each keyframe, once the joints stand still.
"""

import math
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from nao_coach.core.types import JointAngles, Keyframe, MotionResult, RobotError

Exchange = Callable[[JointAngles], tuple[float, JointAngles]]

STILL_SECONDS = 0.2  # a joint stands still if, for this long,
STILL_DEGREES = 0.2  # it moves less than this
FROZEN_CLOCK_SECONDS = 3  # real time without progress of the robot's clock


@dataclass(frozen=True)
class Tolerances:
    moving: float
    settled: float
    settle_timeout: float


def play_keyframes(
    exchange: Exchange,
    keyframes: Sequence[Keyframe],
    start: JointAngles,
    tolerances: Tolerances,
    stopped: Callable[[], bool] = lambda: False,
) -> MotionResult:
    exchange = _with_clock_check(exchange)
    current = dict(start)
    largest_lag, settled_error, worst_joint, all_settled = 0.0, 0.0, "", True

    def result(completed):
        return MotionResult(
            completed, largest_lag, all_settled, settled_error, worst_joint,
            within_tolerance=(completed and all_settled
                              and settled_error <= tolerances.settled
                              and largest_lag <= tolerances.moving),
        )

    for keyframe in keyframes:
        goal = current | dict(keyframe.joints)
        begin, _ = exchange(current)
        elapsed = 0.0
        while elapsed < keyframe.seconds:
            if stopped():
                return result(completed=False)
            blend = (1 - math.cos(math.pi * elapsed / keyframe.seconds)) / 2
            targets = {j: current[j] + (goal[j] - current[j]) * blend for j in goal}
            now, angles = exchange(targets)
            largest_lag = max(largest_lag, _largest_error(targets, angles)[0])
            elapsed = now - begin

        settled, angles = _settle(exchange, goal, tolerances.settle_timeout, stopped)
        if stopped():
            return result(completed=False)
        error, joint = _largest_error(goal, angles)
        if error >= settled_error:
            settled_error, worst_joint = error, joint
        all_settled = all_settled and settled
        current = goal
    return result(completed=True)


def _settle(exchange, goal, timeout, stopped):
    """Hold the goal until the joints stand still. Return (settled, angles)."""
    begin, reference = exchange(goal)
    still_since = begin
    while True:
        now, angles = exchange(goal)
        if any(abs(angles[j] - reference[j]) > STILL_DEGREES for j in goal):
            still_since, reference = now, angles
        if now - still_since >= STILL_SECONDS:
            return True, angles
        if now - begin >= timeout or stopped():
            return False, angles


def _largest_error(targets, angles) -> tuple[float, str]:
    return max((abs(angles[joint] - target), joint) for joint, target in targets.items())


def _with_clock_check(exchange: Exchange) -> Exchange:
    """Fail if the robot's clock stops, e.g. because the simulation was paused."""
    last_time, last_progress = None, time.monotonic()

    def checked(targets):
        nonlocal last_time, last_progress
        now, angles = exchange(targets)
        if now != last_time:
            last_time, last_progress = now, time.monotonic()
        elif time.monotonic() - last_progress > FROZEN_CLOCK_SECONDS:
            raise RobotError("The simulation is paused or stopped. Start the coach again.")
        return now, angles

    return checked
