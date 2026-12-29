"""One frame in, smoothed body angles out."""

import math
import time
from collections import defaultdict
from functools import partial

import cv2
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions, vision

from nao_coach.config import ROOT, VisionConfig
from nao_coach.core.types import Observation
from nao_coach.vision.angles import (
    LANDMARKS, add_near_side, body_angles, missing_angles,
)
from nao_coach.vision.orientation import NearSide, turn_angle
from nao_coach.vision.smoothing import OneEuroFilter

INDEX = {name: vision.PoseLandmark[name.upper()].value for name in LANDMARKS}


class VisibleLandmarks:
    """Keeps the landmarks that are confident and inside the image.

    Two thresholds (hysteresis) stop a landmark from flickering in and out.
    """

    def __init__(self, visible_from: float, hidden_below: float):
        if hidden_below > visible_from:
            raise ValueError("hidden_below must not be above visible_from")
        self._visible_from = visible_from
        self._hidden_below = hidden_below
        self._visible: set[str] = set()

    def __call__(self, landmarks) -> dict[str, tuple[float, float]]:
        """`landmarks`: name -> (x, y, confidence), with x and y from 0 to 1."""
        points = {}
        for name, (x, y, confidence) in landmarks.items():
            needed = self._hidden_below if name in self._visible else self._visible_from
            if confidence >= needed and 0 <= x <= 1 and 0 <= y <= 1:
                points[name] = (x, y)
        self._visible = set(points)
        return points


class PoseEstimator:
    """Create and use it in one thread. Times must increase."""

    def __init__(self, config: VisionConfig, input_is_mirrored: bool = False):
        model = ROOT / config.model
        if not model.is_file():
            raise FileNotFoundError(f"{model} is missing; run scripts/setup.ps1")
        self._mirrored = input_is_mirrored
        self._visible = VisibleLandmarks(config.visible_from, config.hidden_below)
        self._filters = defaultdict(
            partial(OneEuroFilter, config.smoothing_hz, config.smoothing_speed))
        self._near_side = NearSide()
        self._last_ms = -1
        self._landmarker = vision.PoseLandmarker.create_from_options(
            vision.PoseLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=str(model)),
                running_mode=vision.RunningMode.VIDEO))

    def process(self, image, frame_time: float, captured_at: float) -> Observation:
        begin = time.perf_counter()
        if self._mirrored:
            # In a mirrored image the model would swap left and right.
            image = cv2.flip(image, 1)
        # The model refuses two frames with the same time.
        self._last_ms = max(round(frame_time * 1000), self._last_ms + 1)
        result = self._landmarker.detect_for_video(
            mp.Image(image_format=mp.ImageFormat.SRGB,
                     data=cv2.cvtColor(image, cv2.COLOR_BGR2RGB)),
            self._last_ms)
        found, turn = {}, None
        if result.pose_landmarks:
            turn = self._turn(result.pose_world_landmarks[0], frame_time)
            person = result.pose_landmarks[0]
            found = {name: (person[i].x, person[i].y, person[i].visibility)
                     for name, i in INDEX.items()}
        points = self._visible(found)
        height, width = image.shape[:2]
        pixels = {name: (x * width, y * height) for name, (x, y) in points.items()}
        side = self._near_side(turn)
        pixels = add_near_side(pixels, side)
        # `side` is part of the key, so that turning around mixes no two arms.
        angles = {name: self._filters[name, name.startswith("near_") and side](
                      angle, frame_time)
                  for name, angle in body_angles(pixels).items()}
        return Observation(frame_time, captured_at, angles, missing_angles(pixels, side),
                           points, image, (time.perf_counter() - begin) * 1000, turn, side)

    def _turn(self, landmarks, frame_time):
        """How far the user is turned, from the smoothed 3D shoulder positions."""
        shoulders = [
            tuple(self._filters[side, axis](getattr(landmarks[INDEX[side]], axis), frame_time)
                  for axis in ("x", "z"))
            for side in ("left_shoulder", "right_shoulder")]
        turn = turn_angle(*shoulders)
        return turn if math.isfinite(turn) else None

    def close(self):
        self._landmarker.close()
