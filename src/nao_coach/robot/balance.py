"""Notices from NAO's own sensors that it is losing its balance.

It uses the gyroscope and accelerometer in the torso and the eight force sensors
in the feet, never the simulator's exact pose.
"""

import math
from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass
from statistics import median

# Our movements keep the torso upright: less than 2 degrees was measured, also
# while squatting. A deliberate fall passes 15 degrees long before the ground.
TILT_LIMIT = 15  # degrees
TIPPING_SPEED = 60  # degrees per second; below 5 was measured while squatting
FEET_LIGHT_BELOW = 0.5  # part of the weight; at least 0.85 was measured
CONFIRM_READINGS = 2  # for the two noisier signs

# The gyroscope is right for fast changes and drifts slowly; the accelerometer is
# right on average and shakes. This is how long the gyroscope is trusted.
FILTER_SECONDS = 0.5
WEIGHT_READINGS = 10  # used to learn how much NAO weighs


@dataclass(frozen=True)
class BalanceReading:
    """x points forward, y to the left, z up."""

    gyro: tuple[float, float, float]  # degrees per second
    acceleration: tuple[float, float, float]  # m/s2; (0, 0, -9.81) when upright
    feet: Mapping[str, float]  # newtons


class BalanceMonitor:
    def __init__(self):
        self.tilt = 0.0  # estimated angle of the torso from upright, in degrees
        self.largest_tilt = 0.0  # since it was last set to 0
        self._pitch = self._roll = 0.0
        self._time: float | None = None
        self._weights = deque(maxlen=WEIGHT_READINGS)
        self._weight: float | None = None
        self._tipping = self._light = 0

    def update(self, time: float, reading: BalanceReading) -> str | None:
        """Return what is wrong, or None while NAO stands well."""
        self._estimate_tilt(time, reading)
        speed = math.hypot(*reading.gyro[:2])
        self._tipping = self._tipping + 1 if speed > TIPPING_SPEED else 0
        self._light = self._light + 1 if self._feet_are_light(reading) else 0
        if self.tilt > TILT_LIMIT:
            return f"the torso leans {self.tilt:.0f} degrees"
        if self._tipping >= CONFIRM_READINGS:
            return f"the torso turns at {speed:.0f} degrees per second"
        if self._light >= CONFIRM_READINGS:
            return "the feet have lost contact with the floor"
        return None

    def _estimate_tilt(self, time, reading):
        x, y, z = reading.acceleration
        pitch = math.degrees(math.atan2(x, -z))  # positive when leaning forward
        roll = math.degrees(math.atan2(-y, -z))  # positive when leaning right
        if self._time is None:
            self._pitch, self._roll = pitch, roll
        elif time > self._time:
            step = time - self._time
            trust = FILTER_SECONDS / (FILTER_SECONDS + step)
            self._roll = trust * (self._roll + reading.gyro[0] * step) + (1 - trust) * roll
            self._pitch = trust * (self._pitch + reading.gyro[1] * step) + (1 - trust) * pitch
        self._time = time
        self.tilt = math.hypot(self._pitch, self._roll)
        self.largest_tilt = max(self.largest_tilt, self.tilt)

    def _feet_are_light(self, reading):
        force = sum(reading.feet.values())
        if self._weight is None:
            self._weights.append(force)
            if len(self._weights) == WEIGHT_READINGS:
                self._weight = median(self._weights)
            return False
        return force < FEET_LIGHT_BELOW * self._weight
