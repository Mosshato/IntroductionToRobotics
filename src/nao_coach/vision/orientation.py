"""Which way the user is turned, and which side is nearest the camera."""

import math

# Degrees away from exactly sideways. Two values, so that it does not flicker.
SIDE_ON_FROM = 30
SIDE_ON_UNTIL = 45


def turn_angle(left_shoulder, right_shoulder) -> float:
    """0 = facing the camera, 90 = left side to the camera, -90 = right side.

    Uses the model's 3D landmarks: x to the right of the image, z away from the
    camera.
    """
    return math.degrees(math.atan2(right_shoulder[1] - left_shoulder[1],
                                   left_shoulder[0] - right_shoulder[0]))


class NearSide:
    """The side nearest the camera, or None if the user is not sideways."""

    def __init__(self):
        self._side: str | None = None

    def __call__(self, turn: float | None) -> str | None:
        if turn is None:
            self._side = None
            return None
        side = "left" if turn > 0 else "right"
        allowed = SIDE_ON_UNTIL if side == self._side else SIDE_ON_FROM
        self._side = side if abs(abs(turn) - 90) <= allowed else None
        return self._side
