"""Follows one set: repetitions, mistakes and the correction to give.

It only knows angles and an ExerciseSpec, so it works the same for the webcam,
a recording and synthetic data. Time comes from the observations.
"""

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass

from nao_coach.coaching.rep_counter import Attempt, RepCounter
from nao_coach.config import CoachingConfig
from nao_coach.core.types import BodyAngles
from nao_coach.exercises import ExerciseSpec


@dataclass(frozen=True)
class SetUpdate:
    sure: bool  # False: the user is not visible well enough to judge
    reps: int
    attempt: Attempt | None = None  # a repetition that ended in this frame
    mistakes: tuple[str, ...] = ()  # names of the rules broken right now
    correction: str | None = None  # to say now; at most one


class SetTracker:
    def __init__(self, spec: ExerciseSpec, config: CoachingConfig):
        self._spec = spec
        self._config = config
        self._counter = RepCounter(spec.rep_thresholds)
        self._wrong_frames = Counter()
        self._hidden_frames = 0
        self._last_correction = float("-inf")
        self.reps = 0
        self.incomplete_reps = 0
        self.corrections = Counter()

    def update(self, angles: BodyAngles, time: float) -> SetUpdate:
        if any(name not in angles for name in self._spec.needs):
            return self._not_visible()
        self._hidden_frames = 0

        candidates = []  # (priority, name, message)
        attempt = self._counter.update(self._spec.rep_signal(angles))
        if attempt and attempt.counted:
            self.reps += 1
        elif attempt:
            self.incomplete_reps += 1
            incomplete = self._spec.incomplete_rep
            candidates.append((incomplete.priority, "incomplete", incomplete.message))

        mistakes = []
        for rule in self._spec.form_rules:
            if not rule.is_wrong(angles):
                self._wrong_frames[rule.name] = 0
                continue
            self._wrong_frames[rule.name] += 1
            if self._wrong_frames[rule.name] >= self._config.mistake_frames:
                mistakes.append(rule.name)
                candidates.append((rule.priority, rule.name, rule.message))

        return SetUpdate(True, self.reps, attempt, tuple(mistakes),
                         self._choose(candidates, time))

    def interrupt(self):
        """Forget the movement in progress, e.g. after a pause."""
        self._counter.reset()
        self._wrong_frames.clear()

    def _not_visible(self) -> SetUpdate:
        # A few hidden frames are skipped. After more, the movement in progress
        # is forgotten: we do not know what happened while we could not see.
        self._hidden_frames += 1
        sure = self._hidden_frames < self._config.unsure_frames
        if not sure:
            self.interrupt()
        return SetUpdate(sure, self.reps)

    def _choose(self, candidates, time) -> str | None:
        if not candidates or time - self._last_correction < self._config.cooldown_s:
            return None
        _, name, message = min(candidates)
        self._last_correction = time
        self.corrections[name] += 1
        return message


def reposition_message(needs, missing: Mapping[str, tuple[str, ...]],
                       anything_visible: bool) -> str:
    """How to ask the user to move so that the angles in `needs` are visible."""
    if not anything_visible:
        return "I cannot see you. Please stand in front of the camera."
    parts = sorted({part for name in needs for part in missing.get(name, ())})
    return f"I cannot see your {' and '.join(parts)}. Please step back."
