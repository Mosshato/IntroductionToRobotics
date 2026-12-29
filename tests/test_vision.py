"""The pose model itself. Needs the files that scripts/setup.ps1 downloads."""

import cv2
import pytest

from nao_coach.config import ROOT, VisionConfig
from nao_coach.vision.pose import PoseEstimator, VisibleLandmarks

PHOTO = ROOT / "models" / "pose_test.jpg"
needs_model = pytest.mark.skipif(
    not (PHOTO.exists() and (ROOT / VisionConfig().model).exists()),
    reason="run scripts/setup.ps1 first")


def look(image, **options):
    estimator = PoseEstimator(VisionConfig(), **options)
    try:
        for i in range(10):
            seen = estimator.process(image, i / 30, 0)
        return seen
    finally:
        estimator.close()


@needs_model
def test_arms_at_shoulder_height():
    seen = look(cv2.imread(str(PHOTO)))
    for side in ("left", "right"):
        assert seen.angles[f"{side}_arm_raise"] == pytest.approx(90, abs=10)
        assert seen.angles[f"{side}_elbow"] > 160


@needs_model
def test_a_mirrored_camera_can_be_corrected():
    photo = cv2.imread(str(PHOTO))
    normal = look(photo)
    corrected = look(cv2.flip(photo, 1), input_is_mirrored=True)
    assert corrected.points["left_wrist"] == pytest.approx(normal.points["left_wrist"], abs=0.02)
    # He faces the camera, so his left hand is on the right of the image.
    assert normal.points["left_wrist"][0] > normal.points["right_wrist"][0]


@needs_model
def test_hips_outside_the_picture():
    photo = cv2.imread(str(PHOTO))
    seen = look(photo[:int(photo.shape[0] * 0.62)])
    assert "left_arm_raise" not in seen.angles
    assert seen.missing["left_arm_raise"] == ("hips",)


@needs_model
def test_two_frames_may_have_the_same_time():
    """The clock of Windows can stand still between two frames."""
    photo = cv2.imread(str(PHOTO))
    estimator = PoseEstimator(VisionConfig())
    try:
        for time in (1.0, 1.0, 1.0, 0.99, 1.033):
            assert estimator.process(photo, time, 0).points
    finally:
        estimator.close()


def test_confidence_has_two_thresholds():
    visible = VisibleLandmarks(visible_from=0.65, hidden_below=0.45)

    def sees(confidence, x=0.5):
        return bool(visible({"left_hip": (x, 0.5, confidence)}))

    assert [sees(c) for c in (0.55, 0.7, 0.55, 0.4, 0.55)] == [False, True, True, False, False]
    assert not sees(0.99, x=1.1)  # guessed by the model, outside the picture
