"""Runs a session: reacts to events, moves the state machine, directs the robot.

Everything here runs in the main loop, inside EventBus.dispatch() or tick(), and
nothing here waits.
"""

import logging
import time
from collections.abc import Mapping, Sequence

from nao_coach.coaching.tracker import SetTracker, reposition_message
from nao_coach.config import CoachingConfig
from nao_coach.core.events import (
    BalanceLost, BodySeen, CameraFailed, Command, CommandGiven, DemoFinished, EventBus, Progress,
    RobotFailed, StateChanged,
)
from nao_coach.core.interfaces import RobotController, Speaker, Urgency
from nao_coach.core.state_machine import InvalidTransition, State, StateMachine
from nao_coach.core.types import EyeColor, Observation, PlannedExercise, RobotError
from nao_coach.evaluation.latency import LatencyLog
from nao_coach.exercises import ExerciseSpec
from nao_coach.robot.demonstration import prepare_demonstration

log = logging.getLogger(__name__)

WHERE_TO_STAND = {
    "front": "Face the camera and step back, until I can see your arms and hips.",
    "side": "Turn to your right, so that your left side faces the camera. "
            "Step back until I can see you.",
}
REPEAT_REQUEST_S = 6  # how often to repeat "please step back"


class Coach:
    def __init__(self, bus: EventBus, robot: RobotController, speaker: Speaker,
                 exercises: Mapping[str, ExerciseSpec], plan: Sequence[PlannedExercise],
                 config: CoachingConfig, clock=time.perf_counter):
        self._bus = bus
        self._robot = robot
        self._speaker = speaker
        self._exercises = exercises
        self._plan = list(plan)
        self._config = config
        self._clock = clock
        self._index = 0  # exercise in the plan
        self._set = 1
        self._tracker: SetTracker | None = None
        self._latency = LatencyLog()
        self._visible_since: float | None = None
        self._last_request = float("-inf")
        self._rest_ends = 0.0
        self._total_reps = self._total_attempts = 0
        self._demo = None  # the future of the demonstration being played
        self._continue_set = False  # go on with the same set after the demonstration
        self._message, self._level = "Press Begin to start.", "info"
        self.machine = StateMachine(on_change=self._state_changed)
        for event_type, handler in {
            CommandGiven: self._on_command, DemoFinished: self._on_demo_finished,
            RobotFailed: self._on_robot_failed, CameraFailed: self._on_camera_failed,
            BodySeen: self._on_body_seen, BalanceLost: self._on_balance_lost,
        }.items():
            bus.subscribe(event_type, handler)

    @property
    def state(self) -> State:
        return self.machine.state

    @property
    def tracker(self) -> SetTracker | None:
        return self._tracker

    def progress(self) -> Progress:
        angles = tuple(self._spec.needs) if self._plan else ()
        if self.state is State.IDLE or not self._plan:
            return Progress(self.state, message=self._message, level=self._level,
                            angles=angles)
        planned = self._plan[self._index]
        return Progress(self.state, self._spec.display_name, self._set, planned.sets,
                        self._tracker.reps if self._tracker else 0,
                        self._tracker.attempts if self._tracker else 0, planned.reps,
                        self._message, self._level, angles)

    def set_plan(self, plan: Sequence[PlannedExercise]) -> None:
        """Replace the workout. Ignored while one is running."""
        if self.state is State.SUMMARY:
            self.machine.go_to(State.IDLE)
        if self.state is not State.IDLE:
            log.info("the plan cannot change in %s", self.state.name)
            return
        self._plan = list(plan)
        self._index, self._set, self._tracker = 0, 1, None

    def tick(self) -> None:
        """Called regularly by the main loop."""
        if self.state is State.REST:
            left = self._rest_ends - self._clock()
            if left <= 0:
                self._after_rest()
            else:
                self._show(f"Rest: {left:.0f} s", "info")

    # Commands

    def _on_command(self, event: CommandGiven):
        if event.command in (Command.STOP, Command.PAIN):
            self._robot.stop()  # first, and in every state
        try:
            {
                Command.BEGIN: self._begin,
                Command.NEXT: self._next,
                Command.PAUSE: self._pause,
                Command.STOP: self._emergency_stop,
                Command.RESET: self._reset,
                Command.SHOW_AGAIN: self._show_again,
                Command.PAIN: self._pain,
            }[event.command]()
        except InvalidTransition as error:
            log.info("ignored %s: %s", event.command.name, error)

    def _begin(self):
        if self.state is State.PAUSED:
            self.machine.resume()
            return
        if self.state is State.SUMMARY:
            self.machine.go_to(State.IDLE)
        if self.state is State.IDLE and not self._plan:
            self._tell("There is no exercise yet.", "problem")
            return
        if self.state is State.IDLE:
            self._robot.stop()  # it may still be showing the exercise
        self.machine.go_to(State.PROFILE)
        # Stage 7 asks for a profile and creates the plan. Until then the plan
        # comes from config.yaml, so there is nothing to wait for.
        self.machine.go_to(State.PLAN)
        self.machine.go_to(State.POSITIONING)

    def _next(self):
        if self.state is State.POSITIONING:
            self.machine.go_to(State.DEMO)
        elif self.state is State.DEMO:
            self._robot.stop()
            self.machine.go_to(State.EXERCISE)
        elif self.state is State.EXERCISE:
            self._finish_set()
        elif self.state is State.REST:
            self._after_rest()
        elif self.state is State.SUMMARY:
            self.machine.go_to(State.IDLE)
        else:
            raise InvalidTransition(f"nothing comes next in {self.state.name}")

    def _pause(self):
        self.machine.pause()
        self._robot.stop()

    def _emergency_stop(self):
        self.machine.emergency_stop()
        self._tell("Stopped.", "problem", Urgency.HIGH)

    def _pain(self):
        self.machine.emergency_stop()
        self._tell("I stopped the session. Please rest. If the pain does not go away, "
                   "ask a doctor.", "problem", Urgency.HIGH)

    def _reset(self):
        self.machine.reset()
        self._robot.reset()

    def _show_again(self):
        if self.state in (State.IDLE, State.SUMMARY) and self._plan:
            self._robot.stop()
            self._start_demo()  # only to look at; no set follows
        elif self.state is State.DEMO:
            self._robot.stop()
            self._start_demo()
        elif self.state is State.EXERCISE:
            self._continue_set = True
            self.machine.go_to(State.DEMO)
        elif self.state is State.REST and self._set < self._plan[self._index].sets:
            self._set += 1  # the rest ends here; the next set follows
            self.machine.go_to(State.DEMO)
        else:
            raise InvalidTransition(f"there is nothing to show again in {self.state.name}")

    # States

    def _state_changed(self, old: State, new: State):
        log.info("state %s -> %s", old.name, new.name)
        self._bus.publish(StateChanged(old, new))
        self._robot.set_eyes(EyeColor.RED if new is State.EMERGENCY_STOP
                             else EyeColor.NEUTRAL)
        resumed = old is State.PAUSED
        if new is State.IDLE:
            self._show("Press Begin to start.", "info")
        elif new is State.PROFILE:
            self._index, self._set = 0, 1
            self._total_reps = self._total_attempts = 0
            self._tracker = None
            self._continue_set = False
        elif new is State.POSITIONING:
            self._visible_since = None
            self._last_request = self._clock()
            self._tell(WHERE_TO_STAND[self._spec.camera_view], "info")
        elif new is State.DEMO:
            self._start_demo()
        elif new is State.EXERCISE:
            resumed = resumed or self._continue_set
            self._continue_set = False
            if resumed:
                self._tracker.interrupt()
            else:
                self._tracker = SetTracker(self._spec, self._config)
                self._latency = LatencyLog()
            self._tell("Continue." if resumed else "Your turn.", "info")
        elif new is State.REST:
            self._rest_ends = self._clock() + self._plan[self._index].rest_seconds
        elif new is State.SUMMARY:
            self._tell(f"Well done. {self._total_reps} of {self._total_attempts} repetitions "
                       "were correct.", "good")
        elif new is State.PAUSED:
            self._tell("Paused. Press Begin to continue.", "info", Urgency.HIGH)

    @property
    def _spec(self) -> ExerciseSpec:
        return self._exercises[self._plan[self._index].exercise]

    def _start_demo(self):
        demo = prepare_demonstration(self._spec, self._robot.limits)
        self._tell(f"Watch me: {self._spec.display_name}.", "info")
        if demo.notice:
            self._tell(demo.notice, "info")
        try:
            future = self._robot.play(demo.keyframes)
        except RobotError as error:
            self._bus.publish(RobotFailed(str(error)))
            return
        self._demo = future
        future.add_done_callback(self._demo_done)

    def _demo_done(self, future):
        """Called from the robot's thread. Failures arrive as RobotFailed."""
        if (future is self._demo and future.exception() is None
                and future.result().completed):
            self._bus.publish(DemoFinished(future.result()))

    def _on_demo_finished(self, event: DemoFinished):
        if self.state is not State.DEMO:
            return  # paused or stopped just as it finished
        r = event.result
        log.info("demo: lag up to %.1f deg while moving, error %.2f deg once settled (%s), "
                 "torso tilt up to %.1f deg", r.largest_lag, r.settled_error,
                 r.worst_joint, r.largest_tilt)
        if not r.within_tolerance:
            log.warning("the demonstration was not accurate: %s", r)
        self.machine.go_to(State.EXERCISE)

    def _finish_set(self):
        tracker = self._tracker
        self._total_reps += tracker.reps
        self._total_attempts += tracker.attempts
        log.info("set %d of %s: %d correct of %d attempts, not counted for %s, said %s", self._set,
                 self._spec.display_name, tracker.reps, tracker.attempts,
                 dict(tracker.invalid_reps), dict(tracker.corrections))
        log.info("%s", self._latency.summary())
        planned = self._plan[self._index]
        last = self._set >= planned.sets and self._index + 1 >= len(self._plan)
        self.machine.go_to(State.REST)
        if last:
            self._after_rest()  # nothing to rest for
        else:
            self._tell(f"Good. Rest for {planned.rest_seconds} seconds.", "good")

    def _after_rest(self):
        if self._set < self._plan[self._index].sets:
            self._set += 1
            self.machine.go_to(State.EXERCISE)
        elif self._index + 1 < len(self._plan):
            self._index += 1
            self._set = 1
            self._tracker = None
            self.machine.go_to(State.POSITIONING)
        else:
            self.machine.go_to(State.SUMMARY)

    # Watching the user

    def _on_body_seen(self, event: BodySeen):
        if self.state is State.POSITIONING:
            self._check_position(event.observation)
        elif self.state is State.EXERCISE:
            self._follow(event.observation)

    def _check_position(self, seen: Observation):
        if any(name not in seen.angles for name in self._spec.needs):
            self._visible_since = None
            self._robot.set_eyes(EyeColor.RED)
            self._ask_to_reposition(seen)
            return
        self._robot.set_eyes(EyeColor.GREEN)
        if self._visible_since is None:
            self._visible_since = seen.time
            self._show("I can see you. Stay there.", "good")
        if seen.time - self._visible_since >= self._config.positioned_s:
            self.machine.go_to(State.DEMO)

    def _follow(self, seen: Observation):
        update = self._tracker.update(seen.angles, seen.time)
        self._latency.add((self._clock() - seen.captured_at) * 1000)
        if not update.sure:
            self._robot.set_eyes(EyeColor.RED)
            self._ask_to_reposition(seen)
            return
        self._robot.set_eyes(EyeColor.YELLOW if update.mistakes else EyeColor.GREEN)
        if update.text:
            log.info("feedback at %.2f s: %s (said: %s)", seen.time, update.text,
                     update.speech)
            self._show(update.text, "warning")
            self._speaker.say(update.speech)
        elif self._level == "problem":
            self._show(f"I can see you again. Start with {self._spec.start_position}.",
                       "info")
        if update.attempt:
            log.info("rep at %.2f s: peak %.0f deg, %s", seen.time, update.attempt.peak,
                     "counted" if update.attempt.counted
                     else f"not counted: {', '.join(update.attempt.mistakes)}")
        if update.attempt and update.attempt.counted:
            if not update.text:
                self._show("Good.", "good")
            self._speaker.say(str(update.reps), Urgency.LOW)
            if update.reps >= self._plan[self._index].reps:
                self._finish_set()

    def _ask_to_reposition(self, seen: Observation):
        text = reposition_message(self._spec.needs, seen.missing, bool(seen.points),
                                  seen.turn)
        self._show(text, "problem")
        if self._clock() - self._last_request >= REPEAT_REQUEST_S:
            self._last_request = self._clock()
            self._speaker.say(text)

    # Problems

    def _on_robot_failed(self, event: RobotFailed):
        log.error("%s", event.message)
        self._stop_because(event.message)

    def _on_balance_lost(self, event: BalanceLost):
        log.error("NAO lost its balance: %s", event.reason)
        if self.state is not State.EMERGENCY_STOP:
            self.machine.emergency_stop(from_idle=True)
        self._tell("I lost my balance and stopped. Press Reset, and I will stand up again.",
                   "problem", Urgency.HIGH)

    def _on_camera_failed(self, event: CameraFailed):
        log.error("%s", event.message)
        self._robot.stop()
        self._stop_because(event.message)

    def _stop_because(self, message: str):
        try:
            self.machine.emergency_stop()
        except InvalidTransition:
            pass  # no session was running
        self._tell(message, "problem", Urgency.HIGH)

    def _tell(self, text: str, level: str, urgency: Urgency = Urgency.NORMAL):
        """Show and say it."""
        self._show(text, level)
        self._speaker.say(text, urgency)

    def _show(self, text: str, level: str):
        self._message, self._level = text, level
