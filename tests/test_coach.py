import time
from dataclasses import replace

import pytest
from conftest import TOLERANCES, make_spec, observe

from nao_coach.config import CoachingConfig
from nao_coach.core.coach import Coach
from nao_coach.core.events import (
    BalanceLost, BodySeen, CameraFailed, Command, CommandGiven, EventBus, RobotFailed,
)
from nao_coach.core.interfaces import Speaker, Urgency
from nao_coach.core.state_machine import State
from nao_coach.core.types import EyeColor, PlannedExercise
from nao_coach.robot.fake import FakeRobot

CONFIG = CoachingConfig(positioned_s=0.5)
MOVEMENT = [10, 40, 80, 40, 10]


class Session:
    def __init__(self, robot, exercises=None, sets=1, reps=2, rest=20):
        self.bus, self.said, self.robot = EventBus(), [], robot
        self.now = 0.0  # the coach's clock, moved by the test
        self.frame_time = 0.0
        said = self.said

        class Recorder(Speaker):
            def say(self, text, urgency=Urgency.NORMAL):
                said.append(text)

        exercises = {"raise": make_spec()} if exercises is None else exercises
        plan = [PlannedExercise(name, sets, reps, rest, "") for name in exercises]
        self.coach = Coach(self.bus, robot, Recorder(), exercises, plan, CONFIG,
                           clock=lambda: self.now)

    @property
    def state(self):
        return self.coach.state

    def give(self, *commands):
        for command in commands:
            self.bus.publish(CommandGiven(command))
            self.bus.dispatch()

    def see(self, *angles):
        for angle in angles:
            seen = observe({"raise": angle}, self.frame_time) if angle is not None else (
                observe({}, self.frame_time, missing={"raise": ("hips",)}))
            self.bus.publish(BodySeen(seen))
            self.bus.dispatch()
            self.frame_time += 0.1

    def wait_for(self, state):
        deadline = time.monotonic() + 5
        while self.state is not state:
            assert time.monotonic() < deadline, f"still in {self.state}"
            self.bus.dispatch(wait=0.05)

    def start_demo(self):
        self.give(Command.BEGIN)
        assert self.state is State.POSITIONING
        self.see(*[10] * 7)
        assert self.state is State.DEMO

    def start_exercise(self):
        self.start_demo()
        self.wait_for(State.EXERCISE)

    def rest(self, seconds):
        self.now += seconds
        self.coach.tick()
        self.bus.dispatch()


@pytest.fixture
def session(robot):
    return Session(robot)


@pytest.fixture
def slow_robot():
    robot = FakeRobot(TOLERANCES, real_time=True)
    robot.connect()
    yield robot
    robot.close()


def test_a_whole_session(robot):
    session = Session(robot, sets=2)
    session.start_exercise()
    session.see(*MOVEMENT * 2)
    assert session.state is State.REST
    session.rest(19)
    assert session.state is State.REST
    session.rest(2)
    assert session.state is State.EXERCISE
    session.see(*MOVEMENT * 2)
    assert session.state is State.SUMMARY  # no rest after the last set
    assert "Well done. 4 of 4 repetitions were correct." in session.said
    session.give(Command.BEGIN)
    assert session.state is State.POSITIONING


def test_nao_tells_the_user_about_its_limit(session):
    session.start_demo()
    assert any("76 degrees" in text and "90 degrees" in text for text in session.said)


def test_the_demo_waits_until_the_user_is_visible(session):
    session.give(Command.BEGIN)
    session.see(*[None] * 20)
    assert session.state is State.POSITIONING
    assert session.coach.progress().message == "I cannot see your hips. Please step back."
    session.see(10, 10, 10, None, 10, 10, 10)  # not visible for long enough
    assert session.state is State.POSITIONING


def test_the_request_to_move_is_not_repeated_all_the_time(session):
    session.give(Command.BEGIN)
    session.said.clear()
    for _ in range(100):  # ten seconds
        session.now += 0.1
        session.see(None)
    assert session.said == ["I cannot see your hips. Please step back."]


def test_repetitions_are_shown_and_spoken(session):
    session.start_exercise()
    session.see(*MOVEMENT)
    assert session.coach.progress().reps == 1
    assert session.said[-1] == "1"


def test_a_low_repetition_is_corrected(session):
    session.start_exercise()
    session.see(10, 50, 10)
    assert session.said[-1] == "Not counted: higher."
    progress = session.coach.progress()
    assert (progress.reps, progress.attempts) == (0, 1)
    assert progress.message == "Not counted: higher."


def test_only_correct_repetitions_count_towards_the_target(session):
    session.start_exercise()  # the target is 2
    session.see(10, 50, 10, *MOVEMENT, 50, 10)
    assert session.state is State.EXERCISE
    session.see(*MOVEMENT)
    assert session.state is State.SUMMARY
    assert "Well done. 2 of 4 repetitions were correct." in session.said


def test_the_eyes_show_what_nao_thinks(robot):
    from nao_coach.exercises import FormRule

    rule = FormRule("high", lambda body: body["raise"] > 100, "Lower.", priority=1)
    session = Session(robot, {"raise": make_spec(form_rules=[rule])})
    session.start_exercise()

    def eyes_after(*angles):
        session.see(*angles)
        deadline = time.monotonic() + 1
        wanted = robot._wanted_eyes
        while robot.eyes is not wanted and time.monotonic() < deadline:
            time.sleep(0.005)
        return robot.eyes

    assert eyes_after(10, 50) is EyeColor.GREEN
    assert eyes_after(*[110] * 8) is EyeColor.YELLOW
    assert eyes_after(*[None] * 5) is EyeColor.RED
    session.give(Command.STOP)
    assert robot._wanted_eyes is EyeColor.RED


def test_the_exercise_can_change_only_between_workouts(robot):
    session = Session(robot, {"a": make_spec(), "b": make_spec(display_name="Second",
                                                               needs=["raise", "bend"])})
    plan_b = [PlannedExercise("b", 1, 2, 0, "")]
    session.start_exercise()
    session.coach.set_plan(plan_b)
    assert session.coach.progress().exercise == "Test raise"
    session.give(Command.STOP, Command.RESET)
    session.coach.set_plan(plan_b)
    assert session.coach.progress().angles == ("raise", "bend")
    session.give(Command.BEGIN)
    assert session.coach.progress().exercise == "Second"


def test_a_new_exercise_can_be_chosen_after_the_summary(session):
    session.start_exercise()
    session.see(*MOVEMENT * 2)
    assert session.state is State.SUMMARY
    session.coach.set_plan([PlannedExercise("raise", 1, 2, 0, "")])
    assert session.state is State.IDLE


def test_side_view_waits_until_the_user_has_turned(robot):
    session = Session(robot, {"curl": make_spec(camera_view="side")})
    session.give(Command.BEGIN)
    assert "left side faces the camera" in session.said[-1]
    front = replace(observe({}, missing={"raise": ("side view",)}), turn=35)
    session.bus.publish(BodySeen(front))
    session.bus.dispatch()
    assert session.state is State.POSITIONING
    assert session.coach.progress().message == (
        "Turn further to your right, until your left side faces the camera.")


def test_each_exercise_gets_its_turn(robot):
    session = Session(robot, {"a": make_spec(), "b": make_spec(display_name="Second")})
    session.start_exercise()
    session.give(Command.NEXT, Command.NEXT)
    assert session.state is State.POSITIONING
    session.give(Command.NEXT)
    assert any("Second" in text for text in session.said)


def test_pause_stops_the_robot_and_resume_shows_the_demo_again(slow_robot):
    session = Session(slow_robot)
    session.start_demo()
    time.sleep(0.3)
    session.give(Command.PAUSE)
    time.sleep(0.2)
    held = slow_robot.positions["LShoulderRoll"]
    time.sleep(0.3)
    assert session.state is State.PAUSED
    assert slow_robot.positions["LShoulderRoll"] == pytest.approx(held, abs=1)
    session.give(Command.BEGIN)
    assert session.state is State.DEMO
    session.wait_for(State.EXERCISE)


def test_a_pause_keeps_the_count_but_not_the_movement(session):
    session.start_exercise()
    session.see(*MOVEMENT, 40, 80)
    session.give(Command.PAUSE)
    session.see(*MOVEMENT)  # not watched
    session.give(Command.BEGIN)
    session.see(80, 40, 10)
    assert session.coach.progress().reps == 1
    session.see(*MOVEMENT)
    assert session.state is State.SUMMARY


def test_stop_works_during_a_movement(slow_robot):
    session = Session(slow_robot)
    session.start_demo()
    time.sleep(0.3)
    session.give(Command.STOP)
    assert session.state is State.EMERGENCY_STOP
    time.sleep(0.2)
    held = slow_robot.positions["LShoulderRoll"]
    time.sleep(0.3)
    assert slow_robot.positions["LShoulderRoll"] == pytest.approx(held, abs=1)
    session.give(Command.BEGIN, Command.NEXT)
    assert session.state is State.EMERGENCY_STOP  # only reset leaves it
    session.give(Command.RESET)
    assert session.state is State.IDLE


def test_commands_that_make_no_sense_are_ignored(session):
    session.give(Command.NEXT, Command.PAUSE, Command.STOP, Command.RESET)
    assert session.state is State.IDLE


@pytest.mark.parametrize("failure", [RobotFailed, CameraFailed])
def test_a_failure_stops_the_session_and_explains_why(session, failure):
    session.start_exercise()
    session.bus.publish(failure("connection lost"))
    session.bus.dispatch()
    assert session.state is State.EMERGENCY_STOP
    assert session.coach.progress().message == "connection lost"


def test_no_exercises(robot):
    session = Session(robot, {})
    session.give(Command.BEGIN)
    assert session.state is State.IDLE
    assert session.said == ["There is no exercise yet."]


def test_pain_ends_the_session(slow_robot):
    session = Session(slow_robot)
    session.start_demo()
    session.give(Command.PAIN)
    assert session.state is State.EMERGENCY_STOP
    assert "rest" in session.said[-1]
    session.give(Command.BEGIN)
    assert session.state is State.EMERGENCY_STOP


def test_show_again_during_a_set_keeps_the_count(session):
    session.start_exercise()
    session.see(*MOVEMENT, 40, 80)
    session.give(Command.SHOW_AGAIN)
    assert session.state is State.DEMO
    session.wait_for(State.EXERCISE)
    session.see(80, 40, 10)  # the interrupted repetition is forgotten
    assert session.coach.progress().reps == 1
    session.see(*MOVEMENT)
    assert session.state is State.SUMMARY


def test_show_again_during_a_rest_leads_to_the_next_set(robot):
    session = Session(robot, sets=2)
    session.start_exercise()
    session.see(*MOVEMENT, *MOVEMENT)
    assert session.state is State.REST
    session.give(Command.SHOW_AGAIN)
    session.wait_for(State.EXERCISE)
    progress = session.coach.progress()
    assert (progress.set_number, progress.reps) == (2, 0)


def test_show_again_without_a_session_only_shows_the_exercise(slow_robot):
    session = Session(slow_robot)
    session.give(Command.SHOW_AGAIN)
    time.sleep(0.5)
    assert slow_robot.positions["LShoulderRoll"] > 5
    session.bus.dispatch()
    assert session.state is State.IDLE


def test_show_again_restarts_a_demonstration(slow_robot):
    session = Session(slow_robot)
    session.start_demo()
    time.sleep(0.3)
    session.give(Command.SHOW_AGAIN)
    assert session.state is State.DEMO
    session.wait_for(State.EXERCISE)


@pytest.mark.parametrize("with_session", [True, False])
def test_after_a_fall_nao_stops_and_can_be_reset(with_session):
    lost = []
    robot = FakeRobot(TOLERANCES, on_balance_lost=lambda reason: (
        lost.append(reason), session.bus.publish(BalanceLost(reason))), real_time=True)
    session = Session(robot)
    robot.connect()
    try:
        if with_session:
            session.start_demo()
        else:
            session.give(Command.SHOW_AGAIN)
        time.sleep(0.3)
        robot.lean = 40
        session.wait_for(State.EMERGENCY_STOP)
        time.sleep(0.3)
        assert robot.eyes is EyeColor.RED
        assert "lost my balance" in session.said[-1]
        assert len(lost) == 1  # told once, not on every reading
        session.give(Command.RESET)
        assert session.state is State.IDLE
        time.sleep(0.3)
        assert robot.lean == 0 and robot.eyes is EyeColor.NEUTRAL
        session.start_demo()
        session.wait_for(State.EXERCISE)
    finally:
        robot.close()
