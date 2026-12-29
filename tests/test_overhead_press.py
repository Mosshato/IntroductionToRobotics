"""Counting and form rules of the overhead press, on synthetic angles."""

import math

import pytest
from conftest import SyntheticSet

from nao_coach.exercises import load_exercises

SPEC = load_exercises()["overhead_press"]
SHORT = "Not counted: stretch your arms fully above your head."
UNEVEN = "Press both arms up together."


def body(left, right=None):
    """`left` and `right`: 0 = hands at the shoulders, 1 = arms stretched."""
    angles = {}
    for side, part in (("left", left), ("right", left if right is None else right)):
        angles[f"{side}_arm_raise"] = 70 + 98 * part
        angles[f"{side}_elbow"] = 80 + 95 * part
    return angles


def rep(left=1.0, right=None, seconds=3.0):
    right = left if right is None else right
    for i in range(int(seconds * 30) + 1):
        part = (1 - math.cos(2 * math.pi * i / int(seconds * 30))) / 2
        yield body(left * part, right * part)


def play(*movements):
    return SyntheticSet(SPEC).play(*movements)


def test_correct_repetitions_count():
    session = play(*[rep() for _ in range(5)])
    assert session.result == (5, 5)
    assert session.said == []


def test_incomplete_extension():
    session = play(rep(0.55))
    assert session.result == (0, 1)
    assert session.said == [SHORT]


def test_arms_up_with_bent_elbows_are_not_an_extension():
    bent = [a | dict(left_elbow=min(a["left_elbow"], 125),
                     right_elbow=min(a["right_elbow"], 125)) for a in rep()]
    session = play(bent)
    assert session.result == (0, 1)
    assert dict(session.tracker.invalid_reps) == {"incomplete": 1}


@pytest.mark.parametrize("left, right", [(1, 0.4), (0.4, 1), (1, 0)])
def test_uneven_arms(left, right):
    session = play(rep(left, right))
    assert session.result == (0, 1)
    assert session.said == [UNEVEN, "Not counted."]


def test_a_mistake_corrected_during_the_repetition():
    frames = [body(0.9, 0.4) if 30 <= i < 42 else a for i, a in enumerate(rep())]
    assert play(frames).result == (0, 1)


def test_a_glitch_does_not_matter():
    frames = [body(1, 0) if i == 45 else a for i, a in enumerate(rep())]
    session = play(frames)
    assert session.result == (1, 1)
    assert session.said == []


def test_a_bad_repetition_followed_by_a_good_one():
    assert play(rep(0.55), rep()).result == (1, 2)


def test_hanging_or_sideways_arms_are_not_a_press():
    for raised in (15, 90):
        still = dict(left_arm_raise=raised, right_arm_raise=raised,
                     left_elbow=175, right_elbow=175)
        assert play([body(0)] * 5, [still] * 60, [body(0)] * 5).result == (0, 0)
