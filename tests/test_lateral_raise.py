"""Counting and form rules of the real exercise, on synthetic angles."""

import math
import random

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
    def __init__(self):
        self.tracker = SetTracker(SPEC, CONFIG)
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
        return [u.correction for u in self.updates if u.correction]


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


def test_too_low():
    result = Set().play(rep(60))
    assert (result.tracker.reps, result.tracker.incomplete_reps) == (0, 1)
    assert result.said == ["Too low. Raise your arms to shoulder height."]


def test_small_movements_are_not_attempts():
    result = Set().play(rep(38), rep(38))
    assert (result.tracker.reps, result.tracker.incomplete_reps) == (0, 0)
    assert result.said == []


def test_too_high():
    result = Set().play(rep(130))
    assert result.said == ["Too high. Stop at shoulder height."]


@pytest.mark.parametrize("left, right", [(100, 60), (60, 100)])
def test_uneven_arms(left, right):
    assert Set().play(rep(left, right)).said[0] == "Raise both arms to the same height."


def test_one_arm_does_not_count():
    result = Set().play(rep(90, 15))
    assert result.tracker.reps == 0
    assert result.said == ["Raise both arms to the same height."]


def test_bent_elbows_matter_only_while_the_arms_are_raised():
    assert Set().play(rep(elbow=110)).said == ["Straighten your elbows."]
    assert Set().play([body(elbow=90)] * 60).said == []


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
    times = [i / FPS for i, u in enumerate(result.updates) if u.correction]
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
