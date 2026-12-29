"""A robot without a simulator, for tests and for work without CoppeliaSim.

It has NAO's joints and limits, and its joints trail the command like the
simulated ones. Its clock is simulated too, so tests run instantly.
"""

import math
import time

from nao_coach.core.types import EyeColor
from nao_coach.robot.balance import BalanceReading
from nao_coach.robot.nao import REFERENCE_LIMITS
from nao_coach.robot.threaded import ThreadedRobot

STEP_SECONDS = 0.05
RESPONSE = 0.4  # part of the remaining distance covered in one step


class FakeRobot(ThreadedRobot):
    def __init__(self, *args, real_time=False, **kwargs):
        super().__init__(*args, **kwargs)
        self._real_time = real_time
        self._time = 0.0
        self.eyes = EyeColor.NEUTRAL
        self.lean = 0.0  # tests set this to make the robot fall
        self._goal = {joint: limit.clamp(0) for joint, limit in REFERENCE_LIMITS.items()}
        self._angles = dict(self._goal)

    def _open(self):
        return dict(REFERENCE_LIMITS)

    def _exchange(self, targets):
        if self._real_time:
            time.sleep(STEP_SECONDS)
        self._time += STEP_SECONDS
        self._goal.update(targets)
        self._angles = {joint: angle + (self._goal[joint] - angle) * RESPONSE
                        for joint, angle in self._angles.items()}
        lean = math.radians(self.lean)
        return self._time, dict(self._angles), BalanceReading(
            gyro=(0, 0, 0), acceleration=(9.81 * math.sin(lean), 0, -9.81 * math.cos(lean)),
            feet={"LFsr": 24, "RFsr": 24})

    def _stand_again(self):
        self.lean = 0.0
        self._goal = {joint: limit.clamp(0) for joint, limit in REFERENCE_LIMITS.items()}
        self._angles = dict(self._goal)

    def _show_eyes(self, color):
        self.eyes = color

    def _close(self, failure):
        pass
