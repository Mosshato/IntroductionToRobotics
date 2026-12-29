"""Startup and mode selection.

    python -m nao_coach                    run with the webcam and CoppeliaSim
    python -m nao_coach --robot fake       run without CoppeliaSim
    python -m nao_coach --video CLIP       use a recorded clip instead of the webcam
    python -m nao_coach --check            check the robot and its scene, then quit
    python -m nao_coach --list-exercises   show what the registry found
"""

import argparse
import ctypes
import logging
import sys
from pathlib import Path

from nao_coach.config import ROOT, Config, load_config
from nao_coach.core.coach import Coach
from nao_coach.core.events import (
    BalanceLost, BodySeen, CameraFailed, EventBus, ExerciseChosen, RobotFailed, StateChanged,
)
from nao_coach.core.interfaces import PoseSource, RobotController, Speaker, Urgency
from nao_coach.core.log import setup_logging
from nao_coach.core.state_machine import State
from nao_coach.core.types import PlannedExercise, RobotError
from nao_coach.exercises import load_exercises
from nao_coach.robot.motion import Tolerances

log = logging.getLogger(__name__)

LOOP_MS = 5
ES_CONTINUOUS, ES_SYSTEM_REQUIRED, ES_DISPLAY_REQUIRED = 0x80000000, 0x1, 0x2


class SilentSpeaker(Speaker):
    """Only logs. Used when speech is disabled."""

    def say(self, text, urgency=Urgency.NORMAL):
        log.info("NAO: %s", text)


def create_robot(config, on_failure=lambda error: None,
                 on_balance_lost=lambda reason: None) -> RobotController:
    tolerances = Tolerances(config.moving_tolerance_deg, config.settled_tolerance_deg,
                            config.settle_timeout_s)
    if config.kind == "fake":
        from nao_coach.robot.fake import FakeRobot

        return FakeRobot(tolerances, on_failure, on_balance_lost, real_time=True)
    from nao_coach.robot.coppelia import CoppeliaRobot

    return CoppeliaRobot(ROOT / config.scene, config.call_timeout_s, tolerances, on_failure,
                         on_balance_lost)


def create_source(config: Config, video: Path | None, on_failure) -> PoseSource:
    from nao_coach.vision.sources import Recording, Webcam

    if video:
        return Recording(video, config.vision, on_failure)
    return Webcam(config.camera, config.vision, on_failure)


def create_speaker(config: Config) -> Speaker:
    if not config.speech.enabled:
        return SilentSpeaker()
    from nao_coach.audio.speech import WindowsSpeaker

    return WindowsSpeaker(config.speech.rate)


def control_recording(source: PoseSource, event: StateChanged):
    """A recording plays only while the user would be exercising."""
    if event.new is State.EXERCISE:
        source.resume() if event.old is State.PAUSED else source.restart()
    elif event.old is State.EXERCISE:
        source.hold()


def keep_screen_on() -> None:
    """The user exercises away from the keyboard, so Windows would turn off the
    screen or go to sleep. This request ends when the program ends."""
    if not ctypes.windll.kernel32.SetThreadExecutionState(
            ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED):
        log.warning("cannot keep the screen on; it may turn off during a workout")


def default_plan(config: Config, exercise: str) -> list[PlannedExercise]:
    """One exercise, until Stage 7 plans whole workouts."""
    session = config.session
    return [PlannedExercise(exercise, session.sets, session.reps, session.rest_s,
                            "chosen by the user")]


def run(config: Config, exercises, video: Path | None) -> int:
    from PySide6.QtWidgets import QApplication

    from nao_coach.ui.window import CoachWindow

    app = QApplication(sys.argv[:1])
    bus = EventBus()
    speaker = create_speaker(config)
    robot = create_robot(config.robot, lambda error: bus.publish(RobotFailed(str(error))),
                         lambda reason: bus.publish(BalanceLost(reason)))
    source = create_source(config, video, lambda text: bus.publish(CameraFailed(text)))
    try:
        robot.connect()
        log.info("robot ready (%s, %d joints)", config.robot.kind, len(robot.limits))
        source.start()
        chosen = config.session.exercise
        coach = Coach(bus, robot, speaker, exercises, default_plan(config, chosen),
                      config.coaching)
        bus.subscribe(ExerciseChosen,
                      lambda event: coach.set_plan(default_plan(config, event.name)))
        bus.subscribe(StateChanged, lambda event: control_recording(source, event))
        names = {name: spec.display_name for name, spec in exercises.items()}
        window = CoachWindow(bus, config.camera.mirror_preview, names, chosen)

        def loop():
            # Decide first, draw afterwards: drawing must not delay feedback.
            observation = source.latest()
            if observation:
                bus.publish(BodySeen(observation))
            handled = bus.dispatch()
            coach.tick()
            if observation:
                window.show_observation(observation)
            if handled or coach.state is State.REST:
                window.show_progress(coach.progress())

        window.show_progress(coach.progress())
        window.run_every(LOOP_MS, loop)
        window.show()
        keep_screen_on()
        return app.exec()
    finally:
        source.close()
        robot.close()
        speaker.close()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="nao_coach", description="NAO exercise coach")
    parser.add_argument("--robot", choices=["coppelia", "fake"], help="overrides config.yaml")
    parser.add_argument("--video", type=Path, help="recorded clip to use instead of the webcam")
    parser.add_argument("--check", action="store_true", help="check the robot, then quit")
    parser.add_argument("--list-exercises", action="store_true")
    args = parser.parse_args(argv)

    exercises = load_exercises()
    if args.list_exercises:
        for name, spec in exercises.items():
            print(f"{name}: {spec.display_name} ({spec.camera_view} view)")
        print(f"{len(exercises)} exercise(s) found")
        return 0

    config = load_config()
    log.info("logging to %s", setup_logging(config.logging.level, ROOT / config.logging.folder))
    if args.robot:
        config = config.model_copy(
            update={"robot": config.robot.model_copy(update={"kind": args.robot})})
    try:
        if args.check:
            robot = create_robot(config.robot)
            try:
                robot.connect()
                log.info("robot ready (%s, %d joints)", config.robot.kind, len(robot.limits))
            finally:
                robot.close()
            return 0
        if config.session.exercise not in exercises:
            log.error("config.yaml: there is no exercise called %r. Available: %s",
                      config.session.exercise, ", ".join(exercises))
            return 1
        return run(config, exercises, args.video)
    except (RobotError, FileNotFoundError) as error:
        log.error("%s", error)
        return 1
    except KeyboardInterrupt:
        return 0
