"""NAO's joints, without the fingers.

The fake robot uses these limits. The simulated robot only uses the names and
reads its limits from the model.
"""

from nao_coach.core.types import JointLimits

# Measured on NAO.ttm with scripts/inspect_robot.py.
_LEFT = {
    "ShoulderPitch": (-119.5, 119.5), "ShoulderRoll": (-18.0, 76.0),
    "ElbowYaw": (-119.5, 119.5), "ElbowRoll": (-88.5, -2.0), "WristYaw": (-104.5, 104.5),
    "HipYawPitch": (-65.6, 42.4), "HipRoll": (-21.7, 44.3), "HipPitch": (-101.6, 24.7),
    "KneePitch": (-5.3, 121.0), "AnklePitch": (-68.0, 52.9), "AnkleRoll": (-22.3, 45.0),
}
_RIGHT = _LEFT | {
    "ShoulderRoll": (-76.0, 18.0), "ElbowRoll": (2.0, 88.5), "HipRoll": (-42.3, 23.8),
    "HipPitch": (-101.5, 24.8), "AnkleRoll": (-45.0, 22.3),
}
REFERENCE_LIMITS = {
    **{f"L{name}": JointLimits(*limits) for name, limits in _LEFT.items()},
    **{f"R{name}": JointLimits(*limits) for name, limits in _RIGHT.items()},
    "HeadYaw": JointLimits(-119.5, 119.5), "HeadPitch": JointLimits(-38.5, 29.5),
}
