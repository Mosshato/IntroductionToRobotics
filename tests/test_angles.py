import math

import pytest

from nao_coach.vision.angles import add_near_side, body_angles, missing_angles
from nao_coach.vision.orientation import NearSide, turn_angle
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
        "left_arm_raise": ("hips",), "right_arm_raise": ("hips",), "right_elbow": ("arms",),
        "near_arm_raise": ("side view",), "near_elbow": ("side view",),
        "near_knee": ("side view",), "near_torso_lean": ("side view",)}


@pytest.mark.parametrize("side", ["left", "right"])
def test_the_near_side_is_measured_alone(side):
    points = {name: point for name, point in person(left=20, right=60, elbow=70).items()
              if name.startswith(side)}  # the other side is hidden
    points = add_near_side(points, side)
    angles = body_angles(points)
    assert angles["near_elbow"] == pytest.approx(70)
    assert "near_arm_raise" in angles
    assert "near_elbow" not in missing_angles(points, side)


def test_a_hidden_near_hand():
    points = person()
    del points["left_wrist"]
    missing = missing_angles(add_near_side(points, "left"), "left")
    assert missing["near_elbow"] == ("arms",)


def squatting(knee, lean, side="left"):
    """Side view of someone facing right; image y points down."""
    k, t = math.radians(knee / 2), math.radians(lean)
    ankle = (300, 500)
    knee_at = (ankle[0] + 100 * math.sin(k), ankle[1] - 100 * math.cos(k))
    hip = (knee_at[0] - 100 * math.sin(k), knee_at[1] - 100 * math.cos(k))
    shoulder = (hip[0] + 120 * math.sin(t), hip[1] - 120 * math.cos(t))
    return {f"{side}_ankle": ankle, f"{side}_knee": knee_at, f"{side}_hip": hip,
            f"{side}_shoulder": shoulder}


@pytest.mark.parametrize("side", ["left", "right"])
@pytest.mark.parametrize("knee, lean", [(0, 0), (40, 20), (90, 50)])
def test_squat_angles_use_the_near_leg(side, knee, lean):
    angles = body_angles(add_near_side(squatting(knee, lean, side), side))
    assert angles["near_knee"] == pytest.approx(180 - knee)
    assert angles["near_torso_lean"] == pytest.approx(lean)


def test_feet_outside_the_picture():
    points = squatting(40, 20)
    del points["left_ankle"]
    missing = missing_angles(add_near_side(points, "left"), "left")
    assert missing["near_knee"] == ("feet",)
    assert "near_torso_lean" not in missing


@pytest.mark.parametrize("turn", [0, 30, 90, 150, -30, -90])
def test_turn_angle(turn):
    a = math.radians(turn)  # half of the shoulder width is 0.2
    x, z = 0.2 * math.cos(a), 0.2 * math.sin(a)
    assert turn_angle((x, -z), (-x, z)) == pytest.approx(turn)


def test_the_near_side_does_not_flicker():
    near = NearSide()
    turns = [0, 50, 65, 90, 50, 40, 50, None, -90, -130, -140]
    assert [near(t) for t in turns] == [None, None, "left", "left", "left", None, None,
                                        None, "right", "right", None]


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
