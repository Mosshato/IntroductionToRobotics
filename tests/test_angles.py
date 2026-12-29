import math

import pytest

from nao_coach.vision.angles import body_angles, missing_angles
from nao_coach.vision.smoothing import OneEuroFilter


def person(left=0.0, right=0.0, elbow=180.0, lean=0.0):
    """Landmarks in pixels of someone facing the camera, so their left is on the
    right of the image. `left` and `right` are the arm raises."""
    points = {"left_shoulder": (340, 200), "right_shoulder": (260, 200),
              "left_hip": (330, 350), "right_hip": (270, 350)}
    for side, raised, outwards in (("left", left, 1), ("right", right, -1)):
        x, y = points[f"{side}_shoulder"]
        a = math.radians(raised)
        ex, ey = x + outwards * 80 * math.sin(a), y + 80 * math.cos(a)
        b = math.radians(raised + 180 - elbow)
        points[f"{side}_elbow"] = ex, ey
        points[f"{side}_wrist"] = (ex + outwards * 70 * math.sin(b), ey + 70 * math.cos(b))
    t = math.radians(lean)
    return {name: (x * math.cos(t) - y * math.sin(t), x * math.sin(t) + y * math.cos(t))
            for name, (x, y) in points.items()}


@pytest.mark.parametrize("raised", [0, 15, 45, 90, 135, 170])
def test_arm_raise(raised):
    angles = body_angles(person(left=raised, right=raised))
    assert angles["left_arm_raise"] == pytest.approx(raised)
    assert angles["right_arm_raise"] == pytest.approx(raised)


@pytest.mark.parametrize("elbow", [60, 90, 140, 180])
def test_elbow(elbow):
    angles = body_angles(person(left=80, right=80, elbow=elbow))
    assert angles["left_elbow"] == pytest.approx(elbow)
    assert angles["right_elbow"] == pytest.approx(elbow)


def test_left_and_right_are_the_users_own():
    angles = body_angles(person(left=90, right=30))
    assert (round(angles["left_arm_raise"]), round(angles["right_arm_raise"])) == (90, 30)


def test_leaning_does_not_change_the_arm_raise():
    assert body_angles(person(left=70, right=70, lean=15))["left_arm_raise"] == pytest.approx(70)


def test_hidden_points_remove_only_the_angles_that_need_them():
    points = person(left=90, right=90)
    del points["left_hip"], points["right_wrist"]
    assert set(body_angles(points)) == {"left_elbow"}
    assert missing_angles(points) == {
        "left_arm_raise": ("hips",), "right_arm_raise": ("hips",), "right_elbow": ("arms",)}


def test_smoothing_removes_shaking_but_follows_movement():
    still = OneEuroFilter(1.5, 0.05)
    values = [still(90 + (4 if i % 2 else -4), i / 30) for i in range(60)]
    assert max(values[30:]) - min(values[30:]) < 2.5  # the input shakes by 8

    moving = OneEuroFilter(1.5, 0.05)  # 75 degrees per second, a normal raise
    for i in range(37):
        value = moving(i * 2.5, i / 30)
    assert 36 * 2.5 - value < 5


def test_smoothing_starts_again_after_a_gap():
    smooth = OneEuroFilter(1.5, 0.05)
    smooth(10, 0.0)
    assert smooth(90, 2.0) == 90
