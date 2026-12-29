import threading
import time

import pytest
from conftest import TOLERANCES

from nao_coach.core.types import EyeColor, Keyframe, RobotError
from nao_coach.robot import motion, threaded
from nao_coach.robot.coppelia import JOINTS, CoppeliaRobot, check_scene
from nao_coach.robot.fake import FakeRobot
from nao_coach.robot.motion import play_keyframes

RAISE = [Keyframe({"LShoulderRoll": 70}, seconds=2)]


def test_lag_is_tolerated_while_moving_but_accuracy_is_checked_once_settled(robot):
    result = robot.play(RAISE).result(timeout=5)
    assert result.largest_lag > TOLERANCES.settled  # more than allowed at rest
    assert result.settled and result.settled_error < 0.5
    assert result.within_tolerance
    assert robot.positions["LShoulderRoll"] == pytest.approx(70, abs=0.5)


class PerfectRobot:
    """Follows the command exactly, except for the given errors."""

    def __init__(self, offset=0.0, shake=0.0):
        self.time, self.offset, self.shake = 0.0, offset, shake

    def exchange(self, targets):
        self.time += 0.05
        self.shake = -self.shake
        return self.time, {j: a + self.offset + self.shake for j, a in targets.items()}


def play(robot, **options):
    return play_keyframes(robot.exchange, RAISE, {"LShoulderRoll": 0.0}, TOLERANCES, **options)


def test_a_wrong_final_angle_is_reported():
    result = play(PerfectRobot(offset=3))
    assert result.settled and not result.within_tolerance
    assert result.settled_error == pytest.approx(3)
    assert result.worst_joint == "LShoulderRoll"


def test_a_joint_that_never_settles_is_reported():
    robot = PerfectRobot(shake=1)
    result = play(robot)
    assert not result.settled and not result.within_tolerance
    assert robot.time < 2 + TOLERANCES.settle_timeout + 1


def test_a_frozen_clock_is_an_error(monkeypatch):
    monkeypatch.setattr(motion, "FROZEN_CLOCK_SECONDS", 0.05)
    with pytest.raises(RobotError, match="paused"):
        play_keyframes(lambda targets: (1.0, dict(targets)), RAISE,
                       {"LShoulderRoll": 0.0}, TOLERANCES)


def test_poses_outside_the_limits_are_refused(robot):
    with pytest.raises(ValueError, match="LShoulderRoll cannot reach 90"):
        robot.play([Keyframe({"LShoulderRoll": 90}, 1)])
    with pytest.raises(ValueError, match="LTail"):
        robot.play([Keyframe({"LTail": 0}, 1)])


def test_stop_holds_the_pose_and_cancels_waiting_movements():
    robot = FakeRobot(TOLERANCES, real_time=True)
    robot.connect()
    try:
        first, second = robot.play(RAISE), robot.play(RAISE)
        time.sleep(0.8)
        robot.stop()
        assert not first.result(timeout=1).completed
        assert not second.result(timeout=1).completed
        held = robot.positions["LShoulderRoll"]
        assert 0 < held < 69
        # A movement after the stop works, and starts from the held pose.
        after = robot.play([Keyframe({"RShoulderRoll": 0}, 0.2)]).result(timeout=5)
        assert after.completed
        assert robot.positions["LShoulderRoll"] == pytest.approx(held, abs=1)
    finally:
        robot.close()


def test_eyes_change_while_idle_and_while_moving():
    robot = FakeRobot(TOLERANCES, real_time=True)
    robot.connect()
    try:
        for movement in (None, robot.play(RAISE)):
            for color in (EyeColor.GREEN, EyeColor.YELLOW):
                robot.set_eyes(color)
                time.sleep(0.2)
                assert robot.eyes is color
        assert not movement.done()
    finally:
        robot.close()


def test_only_the_robot_thread_uses_the_connection(monkeypatch):
    monkeypatch.setattr(threaded, "HEARTBEAT_SECONDS", 0.02)
    users = []

    class Recorder(FakeRobot):
        def _open(self):
            users.append(threading.get_ident())
            return super()._open()

        def _exchange(self, targets):
            users.append(threading.get_ident())
            return super()._exchange(targets)

        def _close(self, failure):
            users.append(threading.get_ident())

    robot = Recorder(TOLERANCES)
    robot.connect()
    robot.play(RAISE).result(timeout=5)
    calls = len(users)
    time.sleep(0.2)
    assert len(users) > calls  # the heartbeat runs while idle
    robot.close()
    assert len(set(users)) == 1 and users[0] != threading.get_ident()


def test_a_lost_connection_ends_every_movement_with_the_reason(monkeypatch):
    monkeypatch.setattr(threaded, "HEARTBEAT_SECONDS", 0.02)
    failures, lost = [], threading.Event()

    class Unplugged(FakeRobot):
        def _exchange(self, targets):
            if lost.is_set():
                raise RobotError("connection lost")
            return super()._exchange(targets)

    robot = Unplugged(TOLERANCES, failures.append, real_time=True)
    robot.connect()
    movements = [robot.play(RAISE), robot.play(RAISE)]
    lost.set()
    for movement in movements:
        with pytest.raises(RobotError, match="connection lost"):
            movement.result(timeout=2)
    with pytest.raises(RobotError, match="connection lost"):
        robot.play(RAISE)
    robot.close()
    assert [str(f) for f in failures] == ["connection lost"]


def test_a_failed_startup_check_is_raised_by_connect():
    class Blocked(FakeRobot):
        def _open(self):
            raise RobotError("close the dialog")

    robot = Blocked(TOLERANCES)
    with pytest.raises(RobotError, match="close the dialog"):
        robot.connect()
    robot.close()


class SilentSensors:
    """A simulator in which the scripts of the balance sensors do not run."""

    def __init__(self, time):
        self.time = time

    def run_lua(self, code):
        return {"time": self.time, "feet": {}} | dict.fromkeys(JOINTS, 0)


def test_balance_sensors_that_do_not_work_are_an_error(tmp_path):
    robot = CoppeliaRobot(tmp_path, 1, TOLERANCES)
    robot._simulator = SilentSensors(time=0.0)
    robot._exchange({})  # they have not had the time to measure yet
    robot._simulator = SilentSensors(time=2.0)
    with pytest.raises(RobotError, match="balance sensors do not work"):
        robot._exchange({})


GOOD_SCENE = {"path": r"C:\project\scenes\nao_coach.ttt", "recorder": "disabled", "eyes": 4,
              "torso_sensors": 2, "feet": 8,
              "realtime": True, "joints": {name: [0, 1] for name in JOINTS}}


def test_a_good_scene_passes(tmp_path):
    check_scene(GOOD_SCENE, tmp_path / "nao_coach.ttt")


@pytest.mark.parametrize("change, message", [
    ({"path": ""}, "wrong scene is open.*unsaved"),
    ({"path": r"C:\lab\other.ttt"}, "wrong scene is open.*other.ttt"),
    ({"recorder": "active"}, "JointRecorder is active.*build_scene"),
    ({"joints": {}}, "NAO is missing"),
    ({"eyes": 0}, "eyes were not found"),
    ({"torso_sensors": 0}, "balance sensors are missing.*build_scene"),
    ({"realtime": False}, "Real-time mode is off"),
])
def test_scene_problems_have_clear_messages(tmp_path, change, message):
    with pytest.raises(RobotError, match=message):
        check_scene(GOOD_SCENE | change, tmp_path / "nao_coach.ttt")


def test_a_blocked_simulator_gives_a_clear_error_quickly(monkeypatch, tmp_path):
    """Like an open dialog: the connection exists, but nobody answers."""
    from sim import zmqremoteapi

    real = zmqremoteapi.ZMQRemoteAPI
    monkeypatch.setattr(zmqremoteapi, "ZMQRemoteAPI", lambda: real(port=1))
    failures = []
    robot = CoppeliaRobot(tmp_path / "nao_coach.ttt", 0.3, TOLERANCES, failures.append)
    begin = time.monotonic()
    with pytest.raises(RobotError, match="Close any dialog"):
        robot.connect()
    robot.close()
    assert time.monotonic() - begin < 3
    assert failures == []  # connect() already raised it
