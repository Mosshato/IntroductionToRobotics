"""Lateral raises, facing the camera."""

from nao_coach.exercises import (
    ExerciseSpec, FormRule, IncompleteRep, Keyframe, RepThresholds, register_exercise,
)

# The user. An arm raise of 0 is the arm along the body, 90 is shoulder height.
# An elbow of 180 is a straight arm.

TARGET = 90  # shoulder height

THRESHOLDS = RepThresholds(
    bottom=30,  # arms are down; relaxed arms hang at about 10 to 20
    attempt=45,  # above this it is clearly a repetition, not a small movement
    top=75,  # high enough to count: 15 below the target, for measuring error
)
TOO_HIGH = 110  # clearly above the shoulders, where the shoulder joint suffers
UNEVEN = 20  # difference between the arms; about 10 is normal and measuring error
UNEVEN_FROM = 40  # compare the arms only when at least one is being raised
ELBOW_MIN = 140  # a soft bend of 150 to 170 is correct
ELBOW_FROM = 40  # elbows do not matter while the arms hang down


def lower_arm(body):
    return min(body["left_arm_raise"], body["right_arm_raise"])


def higher_arm(body):
    return max(body["left_arm_raise"], body["right_arm_raise"])


def too_high(body):
    return higher_arm(body) > TOO_HIGH


def uneven(body):
    return (higher_arm(body) > UNEVEN_FROM
            and higher_arm(body) - lower_arm(body) > UNEVEN)


def elbows_bent(body):
    return (higher_arm(body) > ELBOW_FROM
            and min(body["left_elbow"], body["right_elbow"]) < ELBOW_MIN)


# NAO. Shoulder roll raises the arm sideways when the arms hang down (shoulder
# pitch 90). NAO stops at 76 degrees and tells the user to go further.

def nao_arms(raised):
    return {"LShoulderPitch": 90, "RShoulderPitch": 90,
            "LShoulderRoll": raised, "RShoulderRoll": -raised,
            "LElbowRoll": -10, "RElbowRoll": 10}


@register_exercise("lateral_raise")
def lateral_raise() -> ExerciseSpec:
    return ExerciseSpec(
        display_name="Lateral raises",
        camera_view="front",
        needs=["left_arm_raise", "right_arm_raise", "left_elbow", "right_elbow"],
        rep_signal=lower_arm,  # so a repetition needs both arms
        rep_thresholds=THRESHOLDS,
        target_angle=TARGET,
        form_rules=[
            FormRule("too_high", too_high, "Too high. Stop at shoulder height.", priority=1),
            FormRule("uneven", uneven, "Raise both arms to the same height.", priority=3),
            FormRule("elbows_bent", elbows_bent, "Straighten your elbows.", priority=4),
        ],
        incomplete_rep=IncompleteRep("Too low. Raise your arms to shoulder height.",
                                     priority=2),
        robot_keyframes=[
            Keyframe(nao_arms(10), seconds=1.5),
            Keyframe(nao_arms(TARGET), seconds=1.5),
            Keyframe(nao_arms(10), seconds=1.5),
            Keyframe(nao_arms(TARGET), seconds=1.5),
            Keyframe(nao_arms(10), seconds=1.5),
        ],
        robot_signal=lambda joints: joints["LShoulderRoll"],
    )
