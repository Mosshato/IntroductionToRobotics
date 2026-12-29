"""Move both of NAO's arms and return them to the initial pose.

Usage: python scripts/move_arms.py [--robot fake]
"""

import argparse

from nao_coach.config import load_config
from nao_coach.core.types import Keyframe, RobotError
from nao_coach.main import create_robot

# Left arm angles. The right arm mirrors every joint except the pitch. With the
# arms down, ElbowYaw must be turned before bending the elbow: at 0 the forearm
# swings inwards and hits the body.
POSES = [
    ("initial pose", dict(ShoulderPitch=0, ShoulderRoll=0, ElbowYaw=0, ElbowRoll=-2)),
    ("arms out to the sides", dict(ShoulderPitch=0, ShoulderRoll=70, ElbowYaw=0, ElbowRoll=-5)),
    ("arms down", dict(ShoulderPitch=80, ShoulderRoll=10, ElbowYaw=-90, ElbowRoll=-5)),
    ("elbows bent", dict(ShoulderPitch=80, ShoulderRoll=10, ElbowYaw=-90, ElbowRoll=-80)),
]


def both_arms(left):
    right = {f"R{name}": angle if name.endswith("Pitch") else -angle
             for name, angle in left.items()}
    return {f"L{name}": angle for name, angle in left.items()} | right


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--robot", choices=["coppelia", "fake"], default="coppelia")
    args = parser.parse_args()
    robot = create_robot(load_config().robot.model_copy(update={"kind": args.robot}))
    try:
        robot.connect()
        for name, pose in POSES[1:] + POSES[:1]:
            result = robot.play([Keyframe(both_arms(pose), seconds=2)]).result(timeout=30)
            print(f"{name:<22} lag while moving {result.largest_lag:5.2f} deg, "
                  f"error once settled {result.settled_error:.2f} deg "
                  f"({result.worst_joint}), within tolerance: {result.within_tolerance}")
    except RobotError as error:
        raise SystemExit(error)
    finally:
        robot.close()


if __name__ == "__main__":
    main()
