"""Finds repetitions: one movement from the start position back to it."""

from collections.abc import Sequence
from dataclasses import dataclass

from nao_coach.exercises import RepThresholds


@dataclass(frozen=True)
class Movement:
    peak: float  # the highest point that all signals reached together
    complete: bool  # False if it turned back before `top`


class RepCounter:
    def __init__(self, thresholds: RepThresholds):
        self._thresholds = thresholds
        self.reset()

    def reset(self):
        """Forget the current movement and wait for the start position."""
        self._ready = False
        self._start_again()

    def _start_again(self):
        self.moving = False
        self._peak = self._highest = float("-inf")

    def update(self, signals: Sequence[float]) -> Movement | None:
        """Return the movement that ended with these values, if one did."""
        if max(signals) > self._thresholds.bottom:
            if self._ready:
                self.moving = True
                self._peak = max(self._peak, min(signals))
                self._highest = max(self._highest, max(signals))
            return None
        peak, highest = self._peak, self._highest
        self._ready = True
        self._start_again()
        if highest < self._thresholds.attempt:
            return None
        return Movement(peak, complete=peak >= self._thresholds.top)
