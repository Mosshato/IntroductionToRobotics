"""Body angles from landmark positions in the image, in degrees.

The angles are measured in the image plane, so the user must face the camera
(or stand sideways, for side view exercises). Movement towards the camera is
not visible in them.

"left" and "right" are the user's own. "near" is the side nearest the camera; it
exists only while the user stands sideways, when the other side is hidden.
"""

import math
from collections.abc import Mapping

Point = tuple[float, float]  # pixels

SHOULDERS_AND_HIPS = ("left_shoulder", "right_shoulder", "left_hip", "right_hip")

# Angle -> the landmarks it needs.
ANGLE_POINTS = {
    "left_arm_raise": ("left_elbow", *SHOULDERS_AND_HIPS),
    "right_arm_raise": ("right_elbow", *SHOULDERS_AND_HIPS),
    "left_elbow": ("left_shoulder", "left_elbow", "left_wrist"),
    "right_elbow": ("right_shoulder", "right_elbow", "right_wrist"),
    "near_arm_raise": ("near_shoulder", "near_elbow", "near_hip"),
    "near_elbow": ("near_shoulder", "near_elbow", "near_wrist"),
    "near_knee": ("near_hip", "near_knee", "near_ankle"),
    "near_torso_lean": ("near_shoulder", "near_hip"),
}
SIDE_VIEW = "side view"  # what is missing when the user is not sideways
BODY_PART = {  # how to name a landmark to the user
    "shoulder": "arms", "elbow": "arms", "wrist": "arms", "hip": "hips",
    "knee": "knees", "ankle": "feet",
}
LANDMARKS = tuple(sorted({point.replace("near", side) for side in ("left", "right")
                          for points in ANGLE_POINTS.values() for point in points}))


def add_near_side(points: Mapping[str, Point], side: str | None) -> dict[str, Point]:
    """Also give the points of the nearest side the names that start with near_."""
    near = {name.replace(side, "near"): point for name, point in points.items()
            if name.startswith(side)} if side else {}
    return {**points, **near}


def body_angles(points: Mapping[str, Point]) -> dict[str, float]:
    """All angles whose landmarks are in `points`."""
    return {name: _measure(name, points) for name, needed in ANGLE_POINTS.items()
            if all(point in points for point in needed)}


def missing_angles(points: Mapping[str, Point],
                   side: str | None = None) -> dict[str, tuple[str, ...]]:
    """The other angles, with the body parts that are hidden."""
    result = {}
    for name, needed in ANGLE_POINTS.items():
        if name.startswith("near_") and side is None:
            result[name] = (SIDE_VIEW,)
            continue
        hidden = {BODY_PART[point.split("_")[1]] for point in needed if point not in points}
        if hidden:
            result[name] = tuple(sorted(hidden))
    return result


def _measure(name, p):
    if name == "near_torso_lean":  # 0 = upright; assumes that the camera is level
        return angle_between((0, -1), _vector(p["near_hip"], p["near_shoulder"]))
    if name == "near_knee":  # 180 = straight leg
        knee = p["near_knee"]
        return angle_between(_vector(knee, p["near_hip"]), _vector(knee, p["near_ankle"]))
    side, kind = name.split("_", 1)
    shoulder, elbow = p[f"{side}_shoulder"], p[f"{side}_elbow"]
    if kind == "elbow":  # 180 = straight arm
        return angle_between(_vector(elbow, shoulder), _vector(elbow, p[f"{side}_wrist"]))
    # arm_raise: 0 = arm along the body, 90 = shoulder height. Measured against
    # the torso, so leaning to one side does not change it.
    if side == "near":
        return angle_between(_vector(shoulder, p["near_hip"]), _vector(shoulder, elbow))
    down = _vector(_middle(p["left_shoulder"], p["right_shoulder"]),
                   _middle(p["left_hip"], p["right_hip"]))
    return angle_between(down, _vector(shoulder, elbow))


def angle_between(a: Point, b: Point) -> float:
    cross = a[0] * b[1] - a[1] * b[0]
    dot = a[0] * b[0] + a[1] * b[1]
    return abs(math.degrees(math.atan2(cross, dot)))


def _vector(start, end):
    return end[0] - start[0], end[1] - start[1]


def _middle(a, b):
    return (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
