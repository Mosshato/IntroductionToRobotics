"""One Euro filter: smooth while still, quick while moving.

Method: Casiez, Roussel and Vogel, "1 Euro Filter", CHI 2012.
"""

import math

SPEED_CUTOFF_HZ = 1.0
GAP_SECONDS = 0.5  # after a longer gap, old values say nothing about new ones


class OneEuroFilter:
    def __init__(self, cutoff_hz: float, speed_factor: float):
        self._cutoff_hz = cutoff_hz
        self._speed_factor = speed_factor
        self._time: float | None = None
        self._value = 0.0
        self._speed = 0.0

    def __call__(self, value: float, time: float) -> float:
        if self._time is None or not 0 < time - self._time <= GAP_SECONDS:
            self._time, self._value, self._speed = time, value, 0.0
            return value
        step = time - self._time
        speed = (value - self._value) / step
        self._speed += _weight(SPEED_CUTOFF_HZ, step) * (speed - self._speed)
        cutoff = self._cutoff_hz + self._speed_factor * abs(self._speed)
        self._value += _weight(cutoff, step) * (value - self._value)
        self._time = time
        return self._value


def _weight(cutoff_hz, step):
    ratio = 2 * math.pi * cutoff_hz * step
    return ratio / (ratio + 1)
