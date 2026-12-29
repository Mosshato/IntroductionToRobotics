"""Startup and mode selection.

    python -m nao_coach                    run (typed commands, until there is a UI)
    python -m nao_coach --robot fake       run without CoppeliaSim
    python -m nao_coach --check            check the robot and its scene, then quit
    python -m nao_coach --list-exercises   show what the registry found
"""

import argparse
import logging
import threading

from nao_coach.config import ROOT, load_config
from nao_coach.core.coach import Coach
from nao_coach.core.events import Command, CommandGiven, EventBus, RobotFailed
from nao_coach.core.interfaces import RobotController, Speaker
from nao_coach.core.log import setup_logging
from nao_coach.core.types import RobotError
from nao_coach.exercises import load_exercises
from nao_coach.robot.motion import Tolerances

log = logging.getLogger(__name__)


class ConsoleSpeaker(Speaker):
    """Prints NAO's speech, until Stage 3 adds sound."""

    def say(self, text):
        print(f"NAO: {text}")


def create_robot(config, on_failure=lambda error: None) -> RobotController:
    tolerances = Tolerances(config.moving_tolerance_deg, config.settled_tolerance_deg,
                            config.settle_timeout_s)
    if config.kind == "fake":
        from nao_coach.robot.fake import FakeRobot

        return FakeRobot(tolerances, on_failure, real_time=True)
    from nao_coach.robot.coppelia import CoppeliaRobot

    return CoppeliaRobot(ROOT / config.scene, config.call_timeout_s, tolerances, on_failure)


def read_commands(bus: EventBus, quit_requested: threading.Event):
    names = {command.name.lower(): command for command in Command}
    print(f"Commands: {', '.join(names)}, quit")
    while True:
        try:
            text = input().strip().lower()
        except EOFError:
            text = "quit"
        if text == "quit":
            quit_requested.set()
            return
        if text in names:
            bus.publish(CommandGiven(names[text]))
        elif text:
            print(f"Unknown command: {text}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="nao_coach", description="NAO exercise coach")
    parser.add_argument("--robot", choices=["coppelia", "fake"], help="overrides config.yaml")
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
    log_file = setup_logging(config.logging.level, ROOT / config.logging.folder)
    log.info("logging to %s", log_file)
    robot_config = config.robot
    if args.robot:
        robot_config = robot_config.model_copy(update={"kind": args.robot})

    bus = EventBus()
    robot = create_robot(robot_config, lambda error: bus.publish(RobotFailed(str(error))))
    try:
        robot.connect()
        log.info("robot ready (%s, %d joints)", robot_config.kind, len(robot.limits))
        if args.check:
            return 0
        coach = Coach(bus, robot, ConsoleSpeaker(), list(exercises.values()))
        quit_requested = threading.Event()
        threading.Thread(target=read_commands, args=(bus, quit_requested), daemon=True).start()
        log.info("state %s", coach.state.name)
        while not quit_requested.is_set():
            bus.dispatch(wait=0.05)
        bus.dispatch()
        return 0
    except RobotError as error:
        log.error("%s", error)
        return 1
    except KeyboardInterrupt:
        return 0
    finally:
        robot.close()
