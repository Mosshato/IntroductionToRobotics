"""Count and check a recorded clip, without the robot, the window or speech.

Usage: python scripts/analyze_clip.py CLIP [--exercise lateral_raise]
The same clip always gives the same result.
"""

import argparse
from pathlib import Path

import cv2

from nao_coach.coaching.tracker import SetTracker
from nao_coach.config import load_config
from nao_coach.exercises import load_exercises
from nao_coach.vision.pose import PoseEstimator


def analyze(clip: Path, exercise: str) -> SetTracker:
    config = load_config()
    tracker = SetTracker(load_exercises()[exercise], config.coaching)
    video = cv2.VideoCapture(str(clip))
    fps = video.get(cv2.CAP_PROP_FPS) or 30
    estimator = PoseEstimator(config.vision)
    frame = unsure = 0
    try:
        while True:
            ok, image = video.read()
            if not ok:
                break
            time = frame / fps
            update = tracker.update(estimator.process(image, time, 0).angles, time)
            frame += 1
            unsure += not update.sure
            if update.attempt:
                kind = ("counted" if update.attempt.counted
                        else f"not counted ({', '.join(update.attempt.mistakes)})")
                print(f"{time:6.2f} s  rep {kind}, peak {update.attempt.peak:.0f} deg")
            if update.text:
                print(f"{time:6.2f} s  shows: {update.text}  says: {update.speech}")
    finally:
        estimator.close()
        video.release()
    if not frame:
        raise SystemExit(f"cannot read {clip}; is it a complete video?")
    print(f"{frame} frames ({unsure} not visible well enough): "
          f"{tracker.reps} correct of {tracker.attempts} attempts, "
          f"not counted for {dict(tracker.invalid_reps)}, said {dict(tracker.corrections)}")
    return tracker


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("clip", type=Path)
    parser.add_argument("--exercise", choices=list(load_exercises()), default="lateral_raise")
    args = parser.parse_args()
    if not args.clip.is_file():
        raise SystemExit(f"there is no clip called {args.clip}")
    analyze(args.clip, args.exercise)


if __name__ == "__main__":
    main()
