"""Partial squats, with one side to the camera."""

from nao_coach.exercises import (
    ExerciseSpec, FormRule, IncompleteRep, Keyframe, RepThresholds, register_exercise,
)

# The user. The signal is how far the knee is bent: 0 is a straight leg.

TARGET = 80  # a partial squat; the thighs would be level at about 100 to 110

THRESHOLDS = RepThresholds(
    bottom=25,  # standing again; standing legs measure about 0 to 15
    attempt=35,  # above this it is clearly a squat, not a shift of weight
    top=65,  # deep enough: 15 above the target, for measuring error
)
LEAN = 45  # torso against the vertical; 20 to 35 is normal in a squat
LEAN_FROM = 30  # bending over with straight legs is not a squat


def bend(body):
    return 180 - body["near_knee"]


def leans_forward(body):
    return bend(body) > LEAN_FROM and body["near_torso_lean"] > LEAN


# NAO. Its depth is separate from the user's target. Hips and ankles each bend
# half as much as the knees, so the feet stay flat, the torso stays upright and
# the hips stay above the ankles. 95 degrees passed 20 demos in a row; at 100
# the balance alarm stopped 3 of 20 (see docs/sensors.md).

NAO_WARM_UP = 40  # a shallow one first; NAO goes deeper only if that was stable
NAO_DEPTH = 95


def nao_pose(knees, arms):
    pose = {"LShoulderPitch": arms, "RShoulderPitch": arms,
            "LShoulderRoll": 8, "RShoulderRoll": -8,
            "LElbowYaw": 0, "RElbowYaw": 0, "LElbowRoll": -5, "RElbowRoll": 5}
    for side in "LR":
        pose |= {f"{side}HipPitch": -knees / 2, f"{side}KneePitch": knees,
                 f"{side}AnklePitch": -knees / 2}
    return pose


STANDING = nao_pose(knees=0, arms=85)


@register_exercise("partial_squat")
def partial_squat() -> ExerciseSpec:
    return ExerciseSpec(
        display_name="Partial squats",
        camera_view="side",
        needs=["near_knee", "near_torso_lean"],
        rep_signals=lambda body: [bend(body)],
        rep_thresholds=THRESHOLDS,
        target_angle=TARGET,
        form_rules=[
            FormRule("leans_forward", leans_forward, "Keep your chest up.", priority=1),
        ],
        incomplete_rep=IncompleteRep("Bend your knees more.", priority=2),
        robot_keyframes=[
            Keyframe(STANDING, seconds=1.5),
            Keyframe(nao_pose(NAO_WARM_UP, arms=40), seconds=2),
            Keyframe(STANDING, seconds=2),
            Keyframe(nao_pose(NAO_DEPTH, arms=10), seconds=3.5),
            Keyframe(STANDING, seconds=3.5),
        ],
        robot_signal=lambda joints: joints.get("LKneePitch", 0),
        start_position="your legs straight",
    )
