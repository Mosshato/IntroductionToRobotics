"""Follows one set: repetitions, mistakes and the feedback to give.

It only knows angles and an ExerciseSpec, so it works the same for the webcam,
a recording and synthetic data. Time comes from the observations.
"""

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass

from nao_coach.coaching.rep_counter import RepCounter
from nao_coach.config import CoachingConfig
from nao_coach.core.types import BodyAngles
from nao_coach.exercises import ExerciseSpec, FormRule, IncompleteRep

# Names of the mistakes that are not form rules.
INCOMPLETE = "incomplete"  # turned back before the top
INCOMPLETE_RETURN = "incomplete_return"  # went up again before the bottom


@dataclass(frozen=True)
class Attempt:
    peak: float
    mistakes: tuple[str, ...]  # the ones that made it invalid, most important first

    @property
    def counted(self) -> bool:
        return not self.mistakes


@dataclass(frozen=True)
class SetUpdate:
    sure: bool  # False: the user is not visible well enough to judge
    reps: int  # correct repetitions
    attempts: int  # all repetitions
    attempt: Attempt | None = None  # a repetition that ended in this frame
    mistakes: tuple[str, ...] = ()  # names of the rules broken right now
    text: str | None = None  # feedback to show now
    speech: str | None = None  # feedback to say now, shorter if just heard


class SetTracker:
    def __init__(self, spec: ExerciseSpec, config: CoachingConfig):
        self._spec = spec
        self._config = config
        self._counter = RepCounter(spec.rep_thresholds, config.mistake_frames)
        self._return_rule = spec.incomplete_return and FormRule(
            INCOMPLETE_RETURN, lambda body: False, spec.incomplete_return.message,
            spec.incomplete_return.priority)
        self._wrong_frames = Counter()
        self._rep_mistakes: dict[str, FormRule] = {}  # confirmed in this repetition
        self._rep_started = 0.0
        self._hidden_frames = 0
        self._last_correction = float("-inf")
        self._heard: dict[str, float] = {}  # mistake -> when its message was said
        self.reps = 0
        self.attempts = 0
        self.corrections = Counter()  # messages said, by mistake
        self.invalid_reps = Counter()  # attempts not counted, by mistake

    def update(self, angles: BodyAngles, time: float) -> SetUpdate:
        if any(name not in angles for name in self._spec.needs):
            return self._not_visible()
        self._hidden_frames = 0

        was_moving = self._counter.moving
        movement = self._counter.update(self._spec.rep_signals(angles))
        if self._counter.moving and not was_moving:
            self._rep_started = time
        confirmed = self._confirmed_mistakes(angles)
        if (self._return_rule and self._counter.returned_early
                and INCOMPLETE_RETURN not in self._rep_mistakes):
            confirmed.append(self._return_rule)
        if self._counter.moving:
            # Remembered until the repetition ends, also if it is fixed earlier.
            self._rep_mistakes.update(
                {rule.name: rule for rule in confirmed if rule.invalidates_rep})

        attempt = text = speech = None
        if movement:
            attempt, text, speech = self._judge(movement, time)
        if not text:
            text = speech = self._correct(confirmed, time)
        if was_moving and not self._counter.moving:
            self._forget_mistakes()
        return SetUpdate(True, self.reps, self.attempts, attempt,
                         tuple(rule.name for rule in confirmed), text, speech)

    def interrupt(self):
        """Forget the movement in progress, e.g. after a pause."""
        self._counter.reset()
        self._forget_mistakes()

    def _forget_mistakes(self):
        self._wrong_frames.clear()
        self._rep_mistakes.clear()

    def _not_visible(self) -> SetUpdate:
        # A few hidden frames are skipped. After more, the movement in progress
        # is forgotten: we do not know what happened while we could not see.
        self._hidden_frames += 1
        sure = self._hidden_frames < self._config.unsure_frames
        if not sure:
            self.interrupt()
        return SetUpdate(sure, self.reps, self.attempts)

    def _confirmed_mistakes(self, angles) -> list[FormRule]:
        """The rules that have been broken for enough frames in a row."""
        confirmed = []
        for rule in self._spec.form_rules:
            if rule.is_wrong(angles):
                self._wrong_frames[rule.name] += 1
                if self._wrong_frames[rule.name] >= self._config.mistake_frames:
                    confirmed.append(rule)
            else:
                self._wrong_frames[rule.name] = 0
        return confirmed

    def _judge(self, movement, time):
        """A repetition ended: does it count, and if not, why?"""
        self.attempts += 1
        reasons: dict[str, FormRule | IncompleteRep] = dict(self._rep_mistakes)
        if not movement.complete:
            reasons[INCOMPLETE] = self._spec.incomplete_rep
        names = sorted(reasons, key=lambda name: reasons[name].priority)
        attempt = Attempt(movement.peak, tuple(names))
        if attempt.counted:
            self.reps += 1
            return attempt, None, None

        self.invalid_reps.update(names)
        name = names[0]
        message = reasons[name].message
        text = f"Not counted: {message[0].lower()}{message[1:]}"
        # The user must always hear that it did not count, so this ignores the
        # cooldown, but it does not repeat what was just said.
        just_heard = self._heard.get(name, float("-inf")) >= min(
            self._rep_started, time - self._config.cooldown_s)
        if just_heard:
            return attempt, text, "Not counted."
        self._said(name, time)
        return attempt, text, text

    def _correct(self, confirmed, time) -> str | None:
        if not confirmed or time - self._last_correction < self._config.cooldown_s:
            return None
        rule = min(confirmed, key=lambda rule: rule.priority)
        self._said(rule.name, time)
        return rule.message

    def _said(self, name, time):
        self._last_correction = self._heard[name] = time
        self.corrections[name] += 1


def reposition_message(needs, missing: Mapping[str, tuple[str, ...]],
                       anything_visible: bool, turn: float | None = None) -> str:
    """How to ask the user to move so that the angles in `needs` are visible."""
    if not anything_visible:
        return "I cannot see you. Please stand in front of the camera."
    parts = sorted({part for name in needs for part in missing.get(name, ())})
    if "side view" in parts and turn is not None:
        return turn_message(turn)
    return f"I cannot see your {' and '.join(parts)}. Please step back."


def turn_message(turn: float) -> str:
    """Which way to turn to stand sideways. `turn` as in Observation."""
    # Either side is fine. Continue the way the user has already turned; from
    # the front, ask for the left side.
    near, onwards, back = (("left", "right", "left") if turn > -20
                           else ("right", "left", "right"))
    if abs(turn) > 90:
        how = f"Turn back a little to your {back}"
    elif abs(turn) > 20:
        how = f"Turn further to your {onwards}"
    else:
        how = f"Turn to your {onwards}"
    return f"{how}, until your {near} side faces the camera."
