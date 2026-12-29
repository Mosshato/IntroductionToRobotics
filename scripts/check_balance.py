"""Play a demonstration many times and measure how well NAO keeps its balance.

Usage: python scripts/check_balance.py [--demos 20] [--exercise partial_squat] [--topple]
CoppeliaSim must be open with scenes/nao_coach.ttt. The coach only uses NAO's
own sensors; this script compares them with the exact values of the simulator.
--topple makes NAO fall on purpose afterwards, to test the detection and reset.
"""

import argparse
import math
import time

from nao_coach.config import ROOT, load_config
from nao_coach.core.types import Keyframe, RobotError
from nao_coach.exercises import load_exercises
from nao_coach.robot.coppelia import CoppeliaRobot
from nao_coach.robot.demonstration import prepare_demonstration
from nao_coach.robot.motion import Tolerances

FALLEN = 45  # degrees of real torso tilt

TRUTH = """
    function truth()
        local up = nao.HeadYaw.parent.worldQuaternion * upright
        local r = {hip = nao.LHipPitch.worldPosition[3], feet = {}}
        local v = up * simEigen.Vector({0, 0, 1})
        r.tilt = math.deg(math.acos(math.min(1, v[3])))
        for name, o in pairs(feet) do
            local p = o.worldPosition
            r.feet[name] = {p[1], p[2], p[3]}
        end
        return r
    end
    simEigen = require 'simEigen'
    upright = nao.HeadYaw.parent.worldQuaternion:inv()
"""


class MeasuredRobot(CoppeliaRobot):
    """Also reads the exact pose, in the same call, so that timing stays the same."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.truth = []
        self._ready = False

    def _exchange(self, targets):
        run_lua = self._simulator.run_lua
        if not self._ready:
            run_lua(TRUTH)
            self._ready = True

        def with_truth(code):
            result = run_lua(code.removesuffix("return r") + "r.truth = truth() return r")
            result["truth"]["force"] = sum(result["feet"].values())
            self.truth.append((result["time"], result["truth"], self._balance.tilt))
            return result

        self._simulator.run_lua = with_truth
        try:
            return super()._exchange(targets)
        finally:
            self._simulator.run_lua = run_lua


def foot_movement(first, last):
    """Millimetres: how far the feet slid, and how far a corner was lifted."""
    pairs = [(first["feet"][name], last["feet"][name]) for name in first["feet"]]
    return (max(math.dist(a[:2], b[:2]) for a, b in pairs) * 1000,
            max(abs(a[2] - b[2]) for a, b in pairs) * 1000)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--demos", type=int, default=20)
    parser.add_argument("--exercise", default="partial_squat")
    parser.add_argument("--topple", action="store_true")
    args = parser.parse_args()

    config = load_config().robot
    lost = []
    robot = MeasuredRobot(
        ROOT / config.scene, config.call_timeout_s,
        Tolerances(config.moving_tolerance_deg, config.settled_tolerance_deg,
                   config.settle_timeout_s),
        on_balance_lost=lambda reason: lost.append((len(robot.truth), reason)))
    robot.connect()
    try:
        demo = prepare_demonstration(load_exercises()[args.exercise], robot.limits)
        begin = robot.truth[-1][1]
        falls, tilts, lifts, drops, lags, errors, slides = 0, [], [], [], [], [], []
        forces, stopped, seconds = [], 0, 0.0
        for number in range(1, args.demos + 1):
            count = len(robot.truth)
            result = robot.play(demo.keyframes).result(timeout=120)
            rows = [row[1] for row in robot.truth[count:]]
            tilts.append(max(row["tilt"] for row in rows))
            lifts.append(max(foot_movement(rows[0], row)[1] for row in rows))
            drops.append((rows[0]["hip"] - min(row["hip"] for row in rows)) * 1000)
            slides.append(foot_movement(rows[0], rows[-1])[0])
            forces.append(min(row["force"] for row in rows[1:]))
            lags.append(result.largest_lag)
            errors.append(result.settled_error)
            seconds += robot.truth[-1][0] - robot.truth[count][0]
            fell = False
            if not result.completed:
                stopped += 1
                time.sleep(2.5)  # does it really fall, or was it a false alarm?
                fell = robot.truth[-1][1]["tilt"] > FALLEN
                falls += fell
            print(f"demo {number:2}: tilt {tilts[-1]:.2f} deg (sensors {result.largest_tilt:.2f}),"
                  f" hips down {drops[-1]:.0f} mm, slid {slides[-1]:.1f} mm, foot lifted "
                  f"{lifts[-1]:.2f} mm, feet carry at least {forces[-1]:.0f} N, lag {lags[-1]:.1f}, error {errors[-1]:.2f}"
                  + ("" if result.completed else f" STOPPED: {lost[-1][1]};"
                     f" {'NAO fell' if fell else 'NAO did not fall'}"), flush=True)
            if not result.completed:
                robot.reset()
        if tilts:
            print(f"\n{args.demos} demos in {seconds:.0f} s of simulation: {stopped} stopped "
                  f"by the balance alarm, {falls} of them real falls\n"
                  f"largest torso tilt {max(tilts):.2f} deg, foot lift {max(lifts):.2f} mm\n"
                  f"the feet always carried at least {min(forces):.0f} N\n"
                  f"hips down {min(drops):.0f} to {max(drops):.0f} mm\n"
                  f"feet slid {max(slides):.1f} mm in the worst demo"
                  + ("" if stopped else  # a reset puts the feet back
                     f", {foot_movement(begin, robot.truth[-1][1])[0]:.1f} mm in total")
                  + "\n"
                  f"largest lag {max(lags):.1f} deg, settled error {max(errors):.2f} deg")
            count = len(robot.truth)
            robot.play([Keyframe({"HeadYaw": 0}, 10)]).result(timeout=60)
            still = foot_movement(robot.truth[count][1], robot.truth[-1][1])[0]
            print(f"standing still for 10 s, the feet slid {still:.1f} mm")
        if args.topple:
            topple(robot, demo, lost)
    finally:
        robot.close()


def topple(robot, demo, lost):
    lost.clear()
    count = len(robot.truth)
    push = {"LAnklePitch": -40, "RAnklePitch": -40}
    result = robot.play([Keyframe(push, 0.5), Keyframe({"HeadYaw": 0}, 2)]).result(timeout=60)
    if not lost:
        print("NAO toppled without an alarm" if robot.truth[-1][1]["tilt"] > FALLEN
              else "NAO did not fall")
        return
    index, reason = lost[0]
    alarm_time, at_alarm, _ = robot.truth[index - 1]
    print(f"\ntoppled on purpose: alarm {alarm_time - robot.truth[count][0]:.2f} s after the "
          f"push began, at a real tilt of {at_alarm['tilt']:.0f} deg: {reason}; "
          f"movement stopped: {not result.completed}")
    time.sleep(2.5)
    print(f"tilt afterwards {robot.truth[-1][1]['tilt']:.0f} deg")
    begin = time.monotonic()
    robot.reset()
    result = robot.play(demo.keyframes[:1]).result(timeout=60)
    print(f"after the reset: tilt {robot.truth[-1][1]['tilt']:.2f} deg, can move again: "
          f"{result.completed} ({time.monotonic() - begin:.1f} s in total)")


if __name__ == "__main__":
    try:
        main()
    except RobotError as error:
        raise SystemExit(error)
