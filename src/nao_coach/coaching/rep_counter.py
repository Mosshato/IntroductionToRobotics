"""Finds repetitions: one movement from the start position back to it."""

from collections.abc import Sequence
from dataclasses import dataclass

from nao_coach.exercises import RepThresholds


@dataclass(frozen=True)
class Movement:
    peak: float  # the highest point that all signals reached together
    complete: bool  # False if it turned back before `top`


class RepCounter:
    """`returned_early` becomes True when the movement goes up a second time
    after coming down only part of the way: below the middle, for at least
    `return_frames` frames, but not to the bottom."""

    def __init__(self, thresholds: RepThresholds, return_frames: int = 1):
        self._thresholds = thresholds
        self._middle = (thresholds.bottom + thresholds.top) / 2
        self._return_frames = return_frames
        self.reset()

    def reset(self):
        """Forget the current movement and wait for the start position."""
        self._ready = False
        self._start_again()

    def _start_again(self):
        self.moving = self.returned_early = False
        self._frames_below_middle = 0
        self._peak = self._highest = float("-inf")

    def update(self, signals: Sequence[float]) -> Movement | None:
        """Return the movement that ended with these values, if one did."""
        if max(signals) > self._thresholds.bottom:
            if self._ready:
                self.moving = True
                self._watch_return(signals)
                self._peak = max(self._peak, min(signals))
                self._highest = max(self._highest, max(signals))
            return None
        peak, highest = self._peak, self._highest
        self._ready = True
        self._start_again()
        if highest < self._thresholds.attempt:
            return None
        return Movement(peak, complete=peak >= self._thresholds.top)

    def _watch_return(self, signals):
        if self._peak < self._thresholds.top:
            return  # still on the way up for the first time
        if max(signals) < self._middle:
            self._frames_below_middle += 1
        elif min(signals) >= self._thresholds.top:
            if self._frames_below_middle >= self._return_frames:
                self.returned_early = True
            self._frames_below_middle = 0
