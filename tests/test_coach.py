import time

import pytest
from conftest import TOLERANCES, make_spec

from nao_coach.core.coach import Coach
from nao_coach.core.events import Command, CommandGiven, EventBus, RobotFailed
from nao_coach.core.interfaces import Speaker
from nao_coach.core.state_machine import State
from nao_coach.robot.fake import FakeRobot


class Session:
    def __init__(self, robot, exercises):
        self.bus, self.said = EventBus(), []
        said = self.said

        class Recorder(Speaker):
            def say(self, text):
                said.append(text)

        self.robot = robot
        self.coach = Coach(self.bus, robot, Recorder(), exercises)

    def give(self, *commands):
        for command in commands:
            self.bus.publish(CommandGiven(command))
            self.bus.dispatch()

    def wait_for(self, state):
        deadline = time.monotonic() + 5
        while self.coach.state is not state:
            assert time.monotonic() < deadline, f"still in {self.coach.state}"
            self.bus.dispatch(wait=0.05)

    def go_to_demo(self):
        self.give(Command.BEGIN, Command.NEXT, Command.NEXT, Command.NEXT)
        assert self.coach.state is State.DEMO


@pytest.fixture
def session(robot):
    return Session(robot, [make_spec()])


@pytest.fixture
def slow_session():
    robot = FakeRobot(TOLERANCES, real_time=True)
    robot.connect()
    yield Session(robot, [make_spec()])
    robot.close()


def test_a_whole_session(session):
    session.go_to_demo()
    session.wait_for(State.EXERCISE)  # the demonstration ends by itself
    session.give(Command.NEXT, Command.NEXT, Command.NEXT)
    assert session.coach.state is State.IDLE


def test_nao_tells_the_user_about_its_limit(session):
    session.go_to_demo()
    assert any("76 degrees" in text and "90 degrees" in text for text in session.said)


def test_each_exercise_gets_its_turn(robot):
    session = Session(robot, [make_spec(), make_spec(display_name="Second")])
    session.go_to_demo()
    session.wait_for(State.EXERCISE)
    session.give(Command.NEXT, Command.NEXT)
    assert session.coach.state is State.POSITIONING
    session.give(Command.NEXT)
    assert any("Second" in text for text in session.said)


def test_pause_stops_the_robot_and_resume_shows_the_demo_again(slow_session):
    slow_session.go_to_demo()
    time.sleep(0.3)
    slow_session.give(Command.PAUSE)
    time.sleep(0.2)
    held = slow_session.robot.positions["LShoulderRoll"]
    time.sleep(0.3)
    assert slow_session.coach.state is State.PAUSED
    assert slow_session.robot.positions["LShoulderRoll"] == pytest.approx(held, abs=1)
    slow_session.give(Command.BEGIN)
    assert slow_session.coach.state is State.DEMO
    slow_session.wait_for(State.EXERCISE)


def test_stop_works_during_a_movement(slow_session):
    slow_session.go_to_demo()
    time.sleep(0.3)
    slow_session.give(Command.STOP)
    assert slow_session.coach.state is State.EMERGENCY_STOP
    time.sleep(0.2)
    held = slow_session.robot.positions["LShoulderRoll"]
    time.sleep(0.3)
    assert slow_session.robot.positions["LShoulderRoll"] == pytest.approx(held, abs=1)
    slow_session.give(Command.BEGIN, Command.NEXT)
    assert slow_session.coach.state is State.EMERGENCY_STOP  # only reset leaves it
    slow_session.give(Command.RESET)
    assert slow_session.coach.state is State.IDLE


def test_commands_that_make_no_sense_are_ignored(session):
    session.give(Command.NEXT, Command.PAUSE, Command.STOP, Command.RESET)
    assert session.coach.state is State.IDLE


def test_a_robot_failure_ends_the_session(session):
    session.give(Command.BEGIN)
    session.bus.publish(RobotFailed("connection lost"))
    session.bus.dispatch()
    assert session.coach.state is State.EMERGENCY_STOP


def test_no_exercises_yet(robot):
    session = Session(robot, [])
    session.go_to_demo()
    assert "There is no exercise to show yet." in session.said
