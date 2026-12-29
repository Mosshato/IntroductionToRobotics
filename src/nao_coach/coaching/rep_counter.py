"""Counts repetitions from one signal."""

from dataclasses import dataclass

from nao_coach.exercises import RepThresholds


@dataclass(frozen=True)
class Attempt:
    peak: float
    counted: bool  # False if it turned back too early


class RepCounter:
    def __init__(self, thresholds: RepThresholds):
        self._thresholds = thresholds
        self.reset()

    def reset(self):
        """Forget the current movement and wait for the start position."""
        self._ready = False
        self._peak = float("-inf")

    def update(self, signal: float) -> Attempt | None:
        """Return the attempt that ended with this value, if one did."""
        if signal > self._thresholds.bottom:
            if self._ready:
                self._peak = max(self._peak, signal)
            return None
        peak, self._peak, self._ready = self._peak, float("-inf"), True
        if peak < self._thresholds.attempt:
            return None
        return Attempt(peak, counted=peak >= self._thresholds.top)
