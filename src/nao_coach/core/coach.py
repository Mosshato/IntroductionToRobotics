"""Runs a session: reacts to events, moves the state machine, directs the robot.

Everything here runs in the main loop, inside EventBus.dispatch().
"""

import logging
from collections.abc import Sequence

from nao_coach.core.events import (
    Command, CommandGiven, DemoFinished, EventBus, RobotFailed, StateChanged,
)
from nao_coach.core.interfaces import RobotController, Speaker
from nao_coach.core.state_machine import InvalidTransition, State, StateMachine
from nao_coach.core.types import RobotError
from nao_coach.exercises import ExerciseSpec
from nao_coach.robot.demonstration import prepare_demonstration

log = logging.getLogger(__name__)

NEXT_STATE = {
    State.PROFILE: State.PLAN,
    State.PLAN: State.POSITIONING,
    State.POSITIONING: State.DEMO,
    State.DEMO: State.EXERCISE,
    State.EXERCISE: State.REST,
    State.SUMMARY: State.IDLE,
}


class Coach:
    def __init__(self, bus: EventBus, robot: RobotController, speaker: Speaker,
                 exercises: Sequence[ExerciseSpec]):
        self._bus = bus
        self._robot = robot
        self._speaker = speaker
        self._exercises = list(exercises)
        self._current = 0
        self.machine = StateMachine(on_change=self._state_changed)
        bus.subscribe(CommandGiven, self._on_command)
        bus.subscribe(DemoFinished, self._on_demo_finished)
        bus.subscribe(RobotFailed, self._on_robot_failed)

    @property
    def state(self) -> State:
        return self.machine.state

    def _on_command(self, event: CommandGiven):
        if event.command is Command.STOP:
            self._robot.stop()  # first, and in every state
        try:
            {
                Command.BEGIN: self._begin,
                Command.NEXT: self._next,
                Command.PAUSE: self._pause,
                Command.STOP: self._emergency_stop,
                Command.RESET: self.machine.reset,
            }[event.command]()
        except InvalidTransition as error:
            log.info("ignored %s: %s", event.command.name, error)

    def _begin(self):
        if self.state is State.PAUSED:
            self.machine.resume()
        else:
            self._current = 0
            self.machine.go_to(State.PROFILE)

    def _next(self):
        if self.state is State.DEMO:
            self._robot.stop()
        if self.state is State.REST:
            self._current += 1
            more = self._current < len(self._exercises)
            self.machine.go_to(State.POSITIONING if more else State.SUMMARY)
        elif self.state in NEXT_STATE:
            self.machine.go_to(NEXT_STATE[self.state])
        else:
            raise InvalidTransition(f"nothing comes next in {self.state.name}")

    def _pause(self):
        self.machine.pause()
        self._robot.stop()

    def _emergency_stop(self):
        self.machine.emergency_stop()
        self._speaker.say("Stopped.")

    def _state_changed(self, old: State, new: State):
        log.info("state %s -> %s", old.name, new.name)
        self._bus.publish(StateChanged(old, new))
        if new is State.DEMO:
            self._start_demo()

    def _start_demo(self):
        if not self._exercises:
            self._speaker.say("There is no exercise to show yet.")
            return
        spec = self._exercises[self._current]
        demo = prepare_demonstration(spec, self._robot.limits)
        self._speaker.say(f"Watch me: {spec.display_name}.")
        if demo.notice:
            self._speaker.say(demo.notice)
        try:
            future = self._robot.play(demo.keyframes)
        except RobotError as error:
            self._bus.publish(RobotFailed(str(error)))
            return
        future.add_done_callback(self._demo_done)

    def _demo_done(self, future):
        """Called from the robot's thread. Failures arrive as RobotFailed."""
        if future.exception() is None and future.result().completed:
            self._bus.publish(DemoFinished(future.result()))

    def _on_demo_finished(self, event: DemoFinished):
        if self.state is not State.DEMO:
            return  # paused or stopped just as it finished
        r = event.result
        log.info("demo: lag up to %.1f deg while moving, error %.2f deg once settled (%s)",
                 r.largest_lag, r.settled_error, r.worst_joint)
        if not r.within_tolerance:
            log.warning("the demonstration was not accurate: %s", r)
        self.machine.go_to(State.EXERCISE)

    def _on_robot_failed(self, event: RobotFailed):
        log.error("%s", event.message)
        try:
            self._emergency_stop()
        except InvalidTransition:
            pass  # no session was running
