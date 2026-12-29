"""Balance monitoring, on synthetic sensor readings and on the FakeRobot."""

import math

import pytest
from conftest import TOLERANCES

from nao_coach.core.types import Keyframe
from nao_coach.robot.balance import BalanceMonitor, BalanceReading
from nao_coach.robot.fake import FakeRobot


def reading(pitch=0.0, roll=0.0, speed=0.0, force=48.0):
    p, r = math.radians(pitch), math.radians(roll)
    return BalanceReading(
        gyro=(0, speed, 0),
        acceleration=(9.81 * math.sin(p), -9.81 * math.sin(r),
                      -9.81 * math.cos(p) * math.cos(r)),
        feet={"left": force / 2, "right": force / 2})


def feed(monitor, *readings, start=0.0):
    """The first problem and the number of readings until then."""
    for i, one in enumerate(readings):
        if problem := monitor.update(start + i * 0.05, one):
            return problem, i
    return None, len(readings)


STANDING = [reading()] * 20


def test_standing_and_small_movements_are_fine():
    monitor = BalanceMonitor()
    swaying = [reading(pitch=4, speed=5 if i % 2 else -5, force=40) for i in range(40)]
    assert feed(monitor, *STANDING, *swaying)[0] is None
    assert monitor.largest_tilt == pytest.approx(4, abs=0.6)


@pytest.mark.parametrize("fall", [{"pitch": 1}, {"pitch": -1}, {"roll": 1}, {"roll": -1}])
def test_leaning_too_far_in_any_direction(fall):
    monitor = BalanceMonitor()
    leaning = [reading(**{axis: sign * i for axis, sign in fall.items()}) for i in range(60)]
    problem, count = feed(monitor, *STANDING, *leaning)
    assert "leans" in problem
    assert count - 20 < 35


def test_a_fast_fall_is_noticed_before_the_torso_is_far_over():
    assert "turns" in feed(BalanceMonitor(), *STANDING, *[reading(speed=100)] * 3)[0]


def test_one_noisy_reading_is_ignored():
    monitor = BalanceMonitor()
    noise = [reading(speed=100), reading(), reading(force=0), reading()]
    assert feed(monitor, *STANDING, *noise, *STANDING)[0] is None


def test_feet_that_leave_the_floor():
    assert "feet" in feed(BalanceMonitor(), *STANDING, *[reading(force=5)] * 3)[0]


def test_gyroscope_and_accelerometer_agree_on_the_direction():
    """A lean of 10 degrees at 20 degrees per second, seen by both sensors."""
    monitor = BalanceMonitor()
    feed(monitor, *STANDING, *[reading(pitch=i, speed=20) for i in range(11)])
    assert monitor.tilt == pytest.approx(10, abs=0.5)


def test_a_robot_that_lost_its_balance_moves_only_after_a_reset():
    lost = []
    robot = FakeRobot(TOLERANCES, on_balance_lost=lost.append)
    robot.connect()
    try:
        pose = [Keyframe({"LShoulderRoll": 40}, 1)]
        robot.lean = 40
        assert not robot.play(pose).result(5).completed
        assert not robot.play(pose).result(5).completed
        assert len(lost) == 1
        robot.reset()
        assert robot.play(pose).result(5).completed
    finally:
        robot.close()


def test_a_reset_does_nothing_while_nao_stands(robot):
    robot.play([Keyframe({"LShoulderRoll": 40}, 1)]).result(5)
    robot.reset()
    robot.play([Keyframe({"HeadYaw": 0}, 0.5)]).result(5)
    assert robot.positions["LShoulderRoll"] == pytest.approx(40, abs=1)


def test_nao_stands_up_slowly_before_the_next_movement(robot):
    robot.play([Keyframe({"LKneePitch": 80, "RKneePitch": 80}, 1)]).result(5)
    begin = robot._time
    robot.play([Keyframe({"LShoulderRoll": 40}, 1)]).result(5)
    assert robot.positions["LKneePitch"] == pytest.approx(0, abs=1)
    assert robot._time - begin > 3.5  # 80 degrees at 30 per second, then 1 second


def test_nothing_is_added_when_the_legs_are_straight(robot):
    begin = robot._time
    robot.play([Keyframe({"LShoulderRoll": 40}, 1)]).result(5)
    assert robot._time - begin < 2
