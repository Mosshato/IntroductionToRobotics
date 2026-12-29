"""Record a test clip with the webcam, into recordings/ (never committed).

Usage: python scripts/record_clip.py NAME [--seconds 30]
Starts after a countdown. Press Q in the window to finish early.
"""

import argparse
import re
import time

import cv2

from nao_coach.config import ROOT, load_config
from nao_coach.vision.sources import open_webcam

COUNTDOWN = 5
FPS = 30


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("name", help="for example: correct_8_reps")
    parser.add_argument("--seconds", type=int, default=30)
    args = parser.parse_args()
    if not re.fullmatch(r"[\w-]+", args.name):
        raise SystemExit("use only letters, digits, - and _ in the name")
    path = ROOT / "recordings" / f"{args.name}.mp4"
    if path.exists():
        raise SystemExit(f"{path} already exists")

    config = load_config().camera
    try:
        camera = open_webcam(config)
    except RuntimeError as error:
        raise SystemExit(error)
    path.parent.mkdir(exist_ok=True)
    writer, written = None, 0
    begin = time.monotonic() + COUNTDOWN
    try:
        while (now := time.monotonic()) < begin + args.seconds:
            ok, image = camera.read()
            if not ok:
                raise SystemExit("the camera stopped")
            if config.input_is_mirrored:
                image = cv2.flip(image, 1)
            if now >= begin:
                if writer is None:
                    size = (image.shape[1], image.shape[0])
                    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"),
                                             FPS, size)
                # Webcams vary their frame rate. Repeat or skip frames so that
                # the clip keeps the real speed.
                while written < (now - begin) * FPS:
                    writer.write(image)
                    written += 1
                text = f"REC {begin + args.seconds - now:.0f}"
            else:
                text = f"Get ready: {begin - now:.0f}"
            preview = cv2.flip(image, 1) if config.mirror_preview else image.copy()
            cv2.putText(preview, text, (20, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.4,
                        (60, 60, 255), 3)
            cv2.imshow("Recording (Q to finish)", preview)
            if cv2.waitKey(1) & 0xFF in (ord("q"), ord("Q")):
                break
    finally:
        camera.release()
        if writer:
            writer.release()
        cv2.destroyAllWindows()
    print(f"saved {path} ({written / FPS:.1f} s)" if written else "nothing was recorded")


if __name__ == "__main__":
    main()
