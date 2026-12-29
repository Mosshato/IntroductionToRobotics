"""Overhead press, facing the camera."""

from nao_coach.exercises import (
    ExerciseSpec, FormRule, IncompleteRep, Keyframe, RepThresholds, register_exercise,
)

# The user. An arm is stretched overhead only if the upper arm points up (arm
# raise near 180) and the elbow is straight (near 180). So an arm is as far up as
# the smaller of the two: about 30 to 90 with the hands at the shoulders, about
# 170 at the top, and small when the arms hang down.

TARGET = 170  # straight up; 180 is rarely reached or measured

THRESHOLDS = RepThresholds(
    bottom=100,  # hands are back at the shoulders, with the elbows at 90 or less
    attempt=115,  # clearly pressing, not just moving in the start position
    # Stretched enough. In test clips a full press measured about 157, and one
    # that stopped with clearly bent elbows about 124; this is in between.
    top=140,
)
UNEVEN = 30  # wider than for lateral raises: the elbows open quickly
UNEVEN_FROM = 115  # the start position does not have to be symmetric


def arms(body):
    return tuple(min(body[f"{side}_arm_raise"], body[f"{side}_elbow"])
                 for side in ("left", "right"))


def uneven(body):
    return max(arms(body)) > UNEVEN_FROM and max(arms(body)) - min(arms(body)) > UNEVEN


# NAO. Shoulder pitch is 90 with the arm down, 0 forward and -90 straight up.
# With the elbows turned by 90 degrees, the forearms point up while the upper
# arms point forward, and do not hit the body.

def nao_arms(pitch, elbow):
    return {"LShoulderPitch": pitch, "RShoulderPitch": pitch,
            "LShoulderRoll": 12, "RShoulderRoll": -12,
            "LElbowYaw": -90, "RElbowYaw": 90,
            "LElbowRoll": -elbow, "RElbowRoll": elbow}


def nao_height(joints):
    return min(90 - joints["LShoulderPitch"], 180 + joints["LElbowRoll"])


DOWN = nao_arms(pitch=85, elbow=5)
START = nao_arms(pitch=20, elbow=85)
UP = nao_arms(pitch=-85, elbow=2)


@register_exercise("overhead_press")
def overhead_press() -> ExerciseSpec:
    return ExerciseSpec(
        display_name="Overhead press",
        camera_view="front",
        needs=["left_arm_raise", "right_arm_raise", "left_elbow", "right_elbow"],
        rep_signals=arms,  # both must reach the top
        rep_thresholds=THRESHOLDS,
        target_angle=TARGET,
        form_rules=[
            FormRule("uneven", uneven, "Press both arms up together.", priority=1),
        ],
        incomplete_rep=IncompleteRep("Stretch your arms fully above your head.",
                                     priority=2),
        robot_keyframes=[
            Keyframe(DOWN, seconds=1.5),  # turn the elbows before bending them
            Keyframe(START, seconds=1.5),
            Keyframe(UP, seconds=2.5),
            Keyframe(START, seconds=2.5),
            Keyframe(UP, seconds=2.5),
            Keyframe(START, seconds=2.5),
            Keyframe(DOWN, seconds=1.5),
        ],
        robot_signal=nao_height,
        start_position="your hands at your shoulders",
    )
