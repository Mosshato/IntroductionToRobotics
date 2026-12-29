import socket

import pytest

from nao_coach.core.types import Observation
from nao_coach.exercises import ExerciseSpec, IncompleteRep, Keyframe, RepThresholds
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
        needs=["raise"],
        rep_signals=lambda body: [body["raise"]],
        rep_thresholds=RepThresholds(bottom=20, attempt=40, top=70),
        target_angle=target,
        form_rules=[],
        incomplete_rep=IncompleteRep("Higher.", priority=2),
        robot_keyframes=[Keyframe(pose(shoulder), 1), Keyframe(pose(0), 1)],
        robot_signal=lambda joints: joints["LShoulderRoll"],
    )
    return ExerciseSpec(**(values | changes))


def observe(angles, time=0.0, captured_at=0.0, missing=None):
    """What the camera would report for these angles."""
    points = {"left_shoulder": (0.5, 0.5)} if angles or missing else {}
    return Observation(time, captured_at, angles, missing or {}, points, None, 0.0)
