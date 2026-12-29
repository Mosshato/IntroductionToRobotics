"""Turns an exercise's ideal movement into one that NAO can perform."""

from collections.abc import Mapping
from dataclasses import dataclass, replace

from nao_coach.core.types import JointLimits, Keyframe
from nao_coach.exercises import ExerciseSpec

NOTICE_FROM_DEGREES = 1  # smaller differences are not worth mentioning
TOO_FAR_FROM_DEGREES = 8  # going a little beyond the target is not worth mentioning


@dataclass(frozen=True)
class Demonstration:
    keyframes: tuple[Keyframe, ...]
    shown_angle: float  # how far NAO goes, on the scale of the human target
    notice: str | None  # what to tell the user if that is not the human target


def prepare_demonstration(
    spec: ExerciseSpec, limits: Mapping[str, JointLimits]
) -> Demonstration:
    keyframes = []
    pose: dict[str, float] = {}
    shown = float("-inf")
    for keyframe in spec.robot_keyframes:
        joints = {joint: limits[joint].clamp(angle)
                  for joint, angle in keyframe.joints.items()}
        keyframes.append(replace(keyframe, joints=joints))
        pose |= joints
        shown = max(shown, spec.robot_signal(pose))
    notice = None
    if spec.target_angle - shown >= NOTICE_FROM_DEGREES:
        notice = (f"I can only reach {shown:.0f} degrees. Your target is "
                  f"{spec.target_angle:.0f} degrees, so go further than I do.")
    elif shown - spec.target_angle >= TOO_FAR_FROM_DEGREES:
        notice = (f"You do not need to go as deep as I do. Your target is "
                  f"{spec.target_angle:.0f} degrees.")
    return Demonstration(tuple(keyframes), shown, notice)
