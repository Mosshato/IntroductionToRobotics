"""Where frames come from: the webcam, or a recorded clip."""

import logging
import threading
import time
from collections.abc import Callable
from pathlib import Path

import cv2

from nao_coach.config import CameraConfig, VisionConfig
from nao_coach.core.interfaces import PoseSource
from nao_coach.vision.pose import PoseEstimator

log = logging.getLogger(__name__)


def open_webcam(config: CameraConfig) -> cv2.VideoCapture:
    camera = cv2.VideoCapture(config.index, cv2.CAP_DSHOW)
    camera.set(cv2.CAP_PROP_FRAME_WIDTH, config.width)
    camera.set(cv2.CAP_PROP_FRAME_HEIGHT, config.height)
    camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    if not camera.isOpened():
        camera.release()
        raise RuntimeError(f"Cannot open camera {config.index}. Is another program using it?")
    return camera


class _ThreadedSource(PoseSource):
    def __init__(self, on_failure: Callable[[str], None]):
        self._on_failure = on_failure
        self._closing = threading.Event()
        self._changed = threading.Condition()  # guards the attributes below
        self._latest = None
        self._threads: list[threading.Thread] = []

    def _start_thread(self, function):
        def run():
            try:
                function()
            except Exception as error:
                log.exception("the camera or video stopped")
                if not self._closing.is_set():
                    self._on_failure(str(error))

        thread = threading.Thread(target=run, name=function.__name__, daemon=True)
        self._threads.append(thread)
        thread.start()

    def latest(self):
        with self._changed:
            observation, self._latest = self._latest, None
            self._changed.notify_all()
        return observation

    def close(self):
        self._closing.set()
        with self._changed:
            self._changed.notify_all()
        for thread in self._threads:
            thread.join(timeout=5)


class Webcam(_ThreadedSource):
    """One thread only captures, another only estimates poses. Both keep just
    the newest result, so a slow moment never builds up delay."""

    def __init__(self, camera: CameraConfig, vision: VisionConfig, on_failure):
        super().__init__(on_failure)
        self._camera_config = camera
        self._vision_config = vision
        self._frame = None

    def start(self):
        self._start_thread(self._capture)
        self._start_thread(self._estimate)

    def _capture(self):
        camera = open_webcam(self._camera_config)
        failures = 0
        try:
            while not self._closing.is_set():
                ok, image = camera.read()
                if ok:
                    failures = 0
                    with self._changed:
                        self._frame = (image, time.perf_counter())
                        self._changed.notify_all()
                else:
                    failures += 1
                    if failures > 30:
                        raise RuntimeError("The camera stopped sending images.")
                    time.sleep(0.03)
        finally:
            camera.release()

    def _estimate(self):
        estimator = PoseEstimator(self._vision_config, self._camera_config.input_is_mirrored)
        try:
            while True:
                with self._changed:
                    while self._frame is None and not self._closing.is_set():
                        self._changed.wait()
                    if self._closing.is_set():
                        return
                    (image, captured_at), self._frame = self._frame, None
                observation = estimator.process(image, captured_at, captured_at)
                with self._changed:
                    self._latest = observation
        finally:
            estimator.close()


class Recording(_ThreadedSource):
    """Plays a clip at its own speed. Unlike the webcam, every frame is used, so
    the same clip gives the same result."""

    def __init__(self, path: Path, vision: VisionConfig, on_failure):
        super().__init__(on_failure)
        self._path = path
        self._vision_config = vision
        self._playing = False
        self._rewind = False

    def start(self):
        if not self._path.is_file():
            raise FileNotFoundError(f"There is no video called {self._path}")
        self._start_thread(self._play)

    def restart(self):
        with self._changed:
            self._rewind = self._playing = True

    def hold(self):
        self._playing = False

    def resume(self):
        self._playing = True

    def _play(self):
        video = cv2.VideoCapture(str(self._path))
        estimator = PoseEstimator(self._vision_config)
        try:
            step = 1 / (video.get(cv2.CAP_PROP_FPS) or 30)
            ok, image = video.read()
            if not ok:
                raise RuntimeError(f"Cannot read the video {self._path}")
            clock, due = 0.0, time.perf_counter()
            while not self._closing.is_set():
                observation = estimator.process(image, clock, time.perf_counter())
                with self._changed:
                    while self._latest is not None and not self._closing.is_set():
                        self._changed.wait()
                    self._latest = observation
                    rewind, self._rewind = self._rewind, False
                if rewind:
                    video.set(cv2.CAP_PROP_POS_FRAMES, 0)
                if self._playing or rewind:
                    ok, following = video.read()
                    if ok:
                        image = following
                    else:
                        log.info("the clip has ended")
                        self._playing = False
                clock += step
                due = max(due + step, time.perf_counter() - step)
                self._closing.wait(max(0, due - time.perf_counter()))
        finally:
            estimator.close()
            video.release()
