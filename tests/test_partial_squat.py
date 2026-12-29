"""Counting, form rules and the demonstration of partial squats."""

import math
from dataclasses import replace

import pytest
from conftest import SyntheticSet

from nao_coach.coaching.tracker import reposition_message
from nao_coach.exercises import load_exercises
from nao_coach.robot.demonstration import prepare_demonstration
from nao_coach.robot.nao import REFERENCE_LIMITS

SPEC = load_exercises()["partial_squat"]
DEEPER = "Not counted: bend your knees more."
CHEST = "Keep your chest up."


def squat(depth=85, lean=30, seconds=1.3):
    """Down and up; the torso leans most at the bottom."""
    frames = int(seconds * 60)
    for i in range(frames + 1):
        part = (1 - math.cos(2 * math.pi * i / frames)) / 2
        yield {"near_knee": 175 - (depth - 5) * part, "near_torso_lean": 5 + (lean - 5) * part}


def play(*movements):
    return SyntheticSet(SPEC).play(*movements)


def test_correct_squats_count():
    session = play(*[squat() for _ in range(5)])
    assert session.result == (5, 5)
    assert session.said == []


def test_not_deep_enough():
    session = play(squat(depth=50))
    assert session.result == (0, 1)
    assert session.said == [DEEPER]


def test_torso_too_far_forward():
    session = play(squat(lean=65))
    assert session.result == (0, 1)
    assert session.said == [CHEST, "Not counted."]


def test_a_mistake_corrected_during_the_squat_still_makes_it_invalid():
    frames = [a | {"near_torso_lean": 60} if 25 <= i < 36 else a
              for i, a in enumerate(squat())]
    assert play(frames, squat()).result == (1, 2)


def test_bending_over_with_straight_legs_is_no_squat():
    session = play([{"near_knee": 170, "near_torso_lean": 80}] * 60)
    assert session.result == (0, 0)
    assert session.said == []


def test_shifting_the_weight_is_no_attempt():
    assert play(squat(depth=30)).result == (0, 0)


def test_hidden_feet():
    message = reposition_message(SPEC.needs, {"near_knee": ("feet",)}, True, 90)
    assert message == "I cannot see your feet. Please step back."


def test_feet_that_leave_the_picture_stop_the_counting():
    frames = [{"near_torso_lean": a["near_torso_lean"]} if 30 <= i < 45 else a
              for i, a in enumerate(squat())]
    assert play(frames).result == (0, 0)


def test_the_robot_keeps_its_feet_flat_and_its_torso_upright():
    for pose in SPEC.robot_keyframes:
        for side in "LR":
            angles = [pose.joints[f"{side}{joint}Pitch"] for joint in ("Hip", "Knee", "Ankle")]
            assert sum(angles) == pytest.approx(0)
            assert angles[0] == pytest.approx(angles[2])


def test_nao_compares_its_depth_with_the_target_of_the_user():
    demo = prepare_demonstration(SPEC, REFERENCE_LIMITS)
    assert SPEC.target_angle == 80
    assert demo.notice.startswith("You do not need to go as deep as I do.")
    deeper = replace(SPEC, target_angle=demo.shown_angle + 15)
    assert "go further than I do" in prepare_demonstration(deeper, REFERENCE_LIMITS).notice
