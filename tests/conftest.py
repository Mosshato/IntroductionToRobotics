import socket

import pytest

from nao_coach.exercises import ExerciseSpec, Keyframe, RepThresholds
from nao_coach.robot.fake import FakeRobot
from nao_coach.robot.motion import Tolerances

TOLERANCES = Tolerances(moving=20, settled=2, settle_timeout=2)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Tests must not need the internet or a running simulator."""

    def refuse(*_):
        raise AssertionError("a test tried to open a network connection")

    monkeypatch.setattr(socket.socket, "connect", refuse)


@pytest.fixture
def robot():
    robot = FakeRobot(TOLERANCES)
    robot.connect()
    yield robot
    robot.close()


def make_spec(shoulder=90.0, target=90.0, **changes):
    """A small exercise in which NAO raises its arms to `shoulder` degrees."""

    def pose(angle):
        return {"LShoulderRoll": angle, "RShoulderRoll": -angle}

    values = dict(
        display_name="Test raise",
        camera_view="front",
        rep_signal=lambda body: body["raise"],
        rep_thresholds=RepThresholds(bottom=20, top=70),
        target_angle=target,
        form_rules=[],
        robot_keyframes=[Keyframe(pose(shoulder), 1), Keyframe(pose(0), 1)],
        robot_signal=lambda joints: joints["LShoulderRoll"],
    )
    return ExerciseSpec(**(values | changes))
