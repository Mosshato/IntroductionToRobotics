"""Counting and form rules of the real exercise, on synthetic angles."""

import math
import random
from dataclasses import replace

import pytest

from nao_coach.coaching.tracker import SetTracker, reposition_message
from nao_coach.config import CoachingConfig
from nao_coach.exercises import load_exercises

FPS = 30
CONFIG = CoachingConfig(mistake_frames=8, unsure_frames=5, cooldown_s=4)
SPEC = load_exercises()["lateral_raise"]


def body(left=15.0, right=None, elbow=165.0):
    return {"left_arm_raise": left, "right_arm_raise": left if right is None else right,
            "left_elbow": elbow, "right_elbow": elbow}


def rep(left=90.0, right=None, elbow=165.0, seconds=3.0):
    right = left if right is None else right
    frames = int(seconds * FPS)
    for i in range(frames + 1):
        part = (1 - math.cos(2 * math.pi * i / frames)) / 2
        yield body(15 + (left - 15) * part, 15 + (right - 15) * part, elbow)


class Set:
    def __init__(self, spec=SPEC):
        self.tracker = SetTracker(spec, CONFIG)
        self.frame = 0
        self.updates = []

    def play(self, *movements):
        for movement in movements:
            for angles in movement:
                self.updates.append(self.tracker.update(angles, self.frame / FPS))
                self.frame += 1
        return self

    @property
    def said(self):
        return [u.speech for u in self.updates if u.speech]

    @property
    def result(self):
        """(correct repetitions, attempts)"""
        return self.tracker.reps, self.tracker.attempts


def test_correct_repetitions_are_counted_without_corrections():
    result = Set().play(*[rep() for _ in range(8)])
    assert result.tracker.reps == 8
    assert result.said == []


def test_noise_does_not_add_or_remove_repetitions():
    noise = random.Random(1)
    movements = [[{name: angle + noise.uniform(-5, 5) for name, angle in angles.items()}
                  for angles in rep()] for _ in range(20)]
    result = Set().play(*movements)
    assert result.tracker.reps == 20
    assert result.said == []


def test_shaking_around_the_top_threshold_counts_once():
    shaking = [body(75 + (3 if i % 2 else -3)) for i in range(60)]
    result = Set().play([body()], shaking, [body()])
    assert result.tracker.reps == 1


def test_a_set_that_starts_with_raised_arms_waits_for_the_start_position():
    assert Set().play([body(90)] * 30, [body()] * 5).tracker.reps == 0


TOO_LOW = "Too low. Raise your arms to shoulder height."
TOO_HIGH = "Too high. Stop at shoulder height."
UNEVEN = "Raise both arms to the same height."
ELBOWS = "Keep your elbows straighter."


# Each mistake alone. Only "too low" cannot be known before the end of the
# repetition; the others have just been heard, so the reason is not repeated.

@pytest.mark.parametrize("movement, mistake, said", [
    (dict(left=60), "incomplete",
     ["Not counted: too low. Raise your arms to shoulder height."]),
    (dict(left=130), "too_high", [TOO_HIGH, "Not counted."]),
    (dict(elbow=110), "elbows_bent", [ELBOWS, "Not counted."]),
    (dict(left=105, right=80), "uneven", [UNEVEN, "Not counted."]),
    (dict(left=80, right=105), "uneven", [UNEVEN, "Not counted."]),
])
def test_a_repetition_with_one_mistake_does_not_count(movement, mistake, said):
    session = Set().play(rep(**movement))
    assert session.result == (0, 1)
    assert dict(session.tracker.invalid_reps) == {mistake: 1}
    assert session.said == said


def change(frames, wrong, **angles):
    """Frames in which some angles are different at the positions in `wrong`."""
    return [a | angles if i in wrong else a for i, a in enumerate(frames)]


BENT = dict(left_elbow=110, right_elbow=110)


def test_a_mistake_corrected_during_the_repetition_still_counts_as_a_mistake():
    session = Set().play(change(rep(), range(30, 40), **BENT))
    assert session.updates[60].mistakes == ()  # form is good again on the way down
    assert session.result == (0, 1)


def test_a_glitch_does_not_invalidate_a_repetition():
    for glitch in (BENT, dict(left_arm_raise=170), dict(right_arm_raise=20)):
        session = Set().play(change(rep(), [45], **glitch))
        assert session.result == (1, 1)
        assert session.said == []


def test_separate_glitches_do_not_add_up():
    session = Set().play(change(rep(), range(30, 60, 2), **BENT))
    assert session.result == (1, 1)


def test_the_next_repetition_starts_clean():
    session = Set().play(rep(130), rep(), rep(elbow=110), rep())
    assert session.result == (2, 4)
    assert [u.attempt.counted for u in session.updates if u.attempt] == [
        False, True, False, True]


def test_two_mistakes_in_one_repetition():
    session = Set().play(rep(130, elbow=110))
    assert session.result == (0, 1)
    end = next(u for u in session.updates if u.attempt)
    assert end.attempt.mistakes == ("too_high", "elbows_bent")
    assert end.text == "Not counted: too high. Stop at shoulder height."


def test_the_reason_is_said_if_only_another_mistake_was_heard():
    # Bent elbows are corrected first. During the cooldown the arms go too high,
    # which is more important and has not been mentioned yet.
    session = Set().play(rep(130, elbow=110, seconds=4))
    assert session.said[0] == ELBOWS
    assert session.said[-1] == "Not counted: too high. Stop at shoulder height."


def test_repeated_bad_repetitions_do_not_repeat_the_reason_every_time():
    session = Set().play(*[rep(60) for _ in range(3)])
    reason = "Not counted: too low. Raise your arms to shoulder height."
    assert session.said == [reason, "Not counted.", reason]


def test_small_movements_are_not_attempts():
    session = Set().play(rep(38), rep(38))
    assert session.result == (0, 0)
    assert session.said == []


def test_one_arm_is_an_attempt_that_does_not_count():
    session = Set().play(rep(90, 15))
    assert session.result == (0, 1)
    assert session.said == [UNEVEN, "Not counted."]


def test_a_repetition_ends_when_both_arms_are_down():
    one_still_up = [body(20, 60)] * 5
    session = Set().play([body()], [body(90)] * 10, one_still_up)
    assert session.result == (0, 0)
    assert session.play([body()]).result == (1, 1)


@pytest.mark.parametrize("elbow", [90, 135])
def test_bent_elbows_do_not_matter_while_the_arms_are_down(elbow):
    frames = [a | dict(left_elbow=elbow, right_elbow=elbow)
              if a["left_arm_raise"] < 38 else a for a in rep()]
    session = Set().play([body(elbow=elbow)] * 60, frames, [body(elbow=elbow)] * 60)
    assert session.result == (1, 1)
    assert session.said == []


def test_a_rule_can_correct_without_invalidating():
    rules = [replace(rule, invalidates_rep=False) for rule in SPEC.form_rules]
    session = Set(replace(SPEC, form_rules=rules)).play(rep(elbow=110))
    assert session.result == (1, 1)
    assert session.said == [ELBOWS]


def test_a_short_mistake_is_ignored():
    raised = [body(90)] * 10
    assert Set().play(raised, [body(130)] * 7, raised).said == []
    assert Set().play(raised, [body(130)] * 8, raised).said != []


def test_the_most_important_mistake_is_said_first():
    result = Set().play([body(130, 60, elbow=100)] * 8)
    assert result.updates[-1].mistakes == ("too_high", "uneven", "elbows_bent")
    assert result.said == ["Too high. Stop at shoulder height."]


def test_corrections_wait_for_the_cooldown():
    result = Set().play([body(130)] * (10 * FPS))
    times = [i / FPS for i, u in enumerate(result.updates) if u.speech]
    assert len(times) == 3
    assert all(b - a >= CONFIG.cooldown_s for a, b in zip(times, times[1:]))


def without_hips(angles):
    return {name: angle for name, angle in angles.items() if "elbow" in name}


def test_a_repetition_that_was_partly_hidden_is_not_counted():
    frames = list(rep())
    hidden = [without_hips(a) if 30 <= i < 60 else a for i, a in enumerate(frames)]
    result = Set().play(hidden)
    assert result.tracker.reps == 0
    assert not result.updates[45].sure
    assert result.play(rep()).tracker.reps == 1  # the next one counts again


def test_a_few_hidden_frames_do_not_matter():
    frames = list(rep())
    hidden = [without_hips(a) if 40 <= i < 44 else a for i, a in enumerate(frames)]
    result = Set().play(hidden)
    assert result.tracker.reps == 1
    assert all(u.sure for u in result.updates)


def test_no_correction_while_unsure():
    wrong = [without_hips(body(130, 60, 90))] * 60
    result = Set().play(wrong)
    assert result.said == [] and result.updates[-1].mistakes == ()


def test_how_to_ask_for_a_better_position():
    missing = {"left_arm_raise": ("hips",), "left_elbow": ("arms",)}
    assert (reposition_message(SPEC.needs, missing, True)
            == "I cannot see your arms and hips. Please step back.")
    assert "stand in front" in reposition_message(SPEC.needs, {}, False)
