"""Biceps curls, with one side to the camera.

Only the arm nearest the camera is judged; the other one is hidden by the body.
"""

from nao_coach.exercises import (
    ExerciseSpec, FormRule, IncompleteRep, Keyframe, RepThresholds, register_exercise,
)

# The user. The signal is how far the elbow is bent: 0 is a straight arm.

TARGET = 130  # the hand is near the shoulder

THRESHOLDS = RepThresholds(
    bottom=40,  # the arm is stretched again; a relaxed arm hangs at 10 to 25
    attempt=60,  # above this it is clearly a curl
    top=110,  # bent enough to count: 20 below the target, for measuring error
)
DRIFT = 30  # upper arm against the torso; 0 to 20 is normal and measuring error
DRIFT_FROM = 40  # the arm may swing freely while it hangs down


def bend(body):
    return 180 - body["near_elbow"]


def elbow_drifts(body):
    return bend(body) > DRIFT_FROM and body["near_arm_raise"] > DRIFT


# NAO. The elbows are turned by 90 degrees first; otherwise the forearms would
# hit the body. The elbow stops at 88 degrees, and NAO tells the user to go further.

def nao_arms(bent):
    return {"LShoulderPitch": 85, "RShoulderPitch": 85,
            "LShoulderRoll": 8, "RShoulderRoll": -8,
            "LElbowYaw": -90, "RElbowYaw": 90,
            "LElbowRoll": -bent, "RElbowRoll": bent}


@register_exercise("biceps_curl")
def biceps_curl() -> ExerciseSpec:
    return ExerciseSpec(
        display_name="Biceps curls",
        camera_view="side",
        needs=["near_elbow", "near_arm_raise"],
        rep_signals=lambda body: [bend(body)],
        rep_thresholds=THRESHOLDS,
        target_angle=TARGET,
        form_rules=[
            FormRule("elbow_drifts", elbow_drifts, "Keep your elbow close to your body.",
                     priority=1),
        ],
        incomplete_rep=IncompleteRep("Bring your hand all the way up to your shoulder.",
                                     priority=2),
        incomplete_return=IncompleteRep("Stretch your arm fully before the next curl.",
                                        priority=3),
        robot_keyframes=[
            Keyframe(nao_arms(5), seconds=1.5),  # turn the elbows before bending them
            Keyframe(nao_arms(TARGET), seconds=2),
            Keyframe(nao_arms(5), seconds=2),
            Keyframe(nao_arms(TARGET), seconds=2),
            Keyframe(nao_arms(5), seconds=2),
        ],
        robot_signal=lambda joints: -joints["LElbowRoll"],
    )
