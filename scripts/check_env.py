"""Check that this computer can run the NAO exercise coach.

Usage: python scripts/check_env.py [--skip NAME ...] [--only NAME ...] [--listen]
Exit code is 0 only if every check that ran has passed.
"""

import argparse
import importlib
import json
import sys
import tempfile
import time
import wave
from pathlib import Path

MODELS = Path(__file__).resolve().parents[1] / "models"
POSE_MODEL = MODELS / "pose_landmarker_full.task"
POSE_PHOTO = MODELS / "pose_test.jpg"
VOSK_MODEL = MODELS / "vosk-model-small-en-us-0.15"
COMMANDS = ["begin", "stop", "pause", "next"]
LIBRARIES = [
    "cv2", "numpy", "mediapipe", "sim", "sim.zmqremoteapi", "pydantic", "yaml",
    "dotenv", "google.genai", "PySide6.QtWidgets", "sounddevice", "vosk",
    "win32com.client", "pygame", "matplotlib", "pytest",
]


def check_imports():
    if sys.version_info[:2] != (3, 12):
        raise RuntimeError(f"Python 3.12 expected, running {sys.version.split()[0]}")
    failed = []
    for name in LIBRARIES:
        try:
            importlib.import_module(name)
        except Exception as error:
            failed.append(f"{name}: {error}")
    if failed:
        raise RuntimeError("; ".join(failed))
    return f"Python {sys.version.split()[0]}, {len(LIBRARIES)} libraries"


def check_pose():
    """Run the real pose model on a photo that contains one person."""
    import cv2
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision

    photo = cv2.imread(str(POSE_PHOTO))
    if photo is None:
        raise RuntimeError(f"cannot read {POSE_PHOTO}; run scripts/setup.ps1")
    image = mp.Image(
        image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(photo, cv2.COLOR_BGR2RGB)
    )
    options = vision.PoseLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(POSE_MODEL)),
        running_mode=vision.RunningMode.VIDEO,
    )
    times = []
    with vision.PoseLandmarker.create_from_options(options) as landmarker:
        for i in range(30):
            begin = time.perf_counter()
            result = landmarker.detect_for_video(image, i * 33)
            times.append((time.perf_counter() - begin) * 1000)
    if len(result.pose_landmarks) != 1:
        raise RuntimeError(f"expected 1 person, found {len(result.pose_landmarks)}")
    return f"1 person found, median {sorted(times)[len(times) // 2]:.0f} ms per frame"


def check_webcam():
    """Read frames for about two seconds. Nothing is saved."""
    import cv2

    camera = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    try:
        if not camera.isOpened():
            raise RuntimeError("cannot open camera 0 (in use, or blocked by privacy settings)")
        for _ in range(10):  # let the exposure settle
            camera.read()
        count, begin, frame = 0, time.perf_counter(), None
        while time.perf_counter() - begin < 2:
            ok, image = camera.read()
            if ok:
                count, frame = count + 1, image
        if frame is None:
            raise RuntimeError("camera opened but returned no frames")
        if frame.std() < 2:
            raise RuntimeError("image is a single colour; is the camera cover closed?")
        height, width = frame.shape[:2]
        return f"{width}x{height}, {count / 2:.0f} FPS, mean brightness {frame.mean():.0f}/255"
    finally:
        camera.release()


def check_microphone():
    import numpy as np
    import sounddevice as sd

    audio = sd.rec(int(2 * 16000), samplerate=16000, channels=1, dtype="int16")
    sd.wait()
    level = float(np.sqrt(np.mean(audio.astype(float) ** 2)))
    if level == 0:
        raise RuntimeError("only digital silence recorded; check mute and privacy settings")
    return f"{sd.query_devices(kind='input')['name']}, level {level:.0f}"


def check_sound():
    """Play a short tone. A person has to confirm that it was audible."""
    import numpy as np
    import sounddevice as sd

    rate = 44100
    t = np.arange(int(0.6 * rate)) / rate
    sd.play((0.2 * np.sin(2 * np.pi * 440 * t)).astype("float32"), rate)
    sd.wait()
    return f"tone sent to {sd.query_devices(kind='output')['name']} (did you hear it?)"


def _recognizer(rate):
    import vosk

    vosk.SetLogLevel(-1)
    if not VOSK_MODEL.is_dir():
        raise RuntimeError(f"{VOSK_MODEL} is missing; run scripts/setup.ps1")
    return vosk.KaldiRecognizer(
        vosk.Model(str(VOSK_MODEL)), rate, json.dumps(COMMANDS + ["[unk]"])
    )


def check_speech():
    """Synthesise each command with the Windows voice and recognise it with Vosk."""
    import win32com.client

    with tempfile.TemporaryDirectory() as folder:
        voice = win32com.client.Dispatch("SAPI.SpVoice")
        files = {word: str(Path(folder) / f"{word}.wav") for word in COMMANDS}
        for word, path in files.items():
            output = win32com.client.Dispatch("SAPI.SpFileStream")
            output.Open(path, 3)  # SSFMCreateForWrite
            voice.AudioOutputStream = output
            voice.Speak(word)
            output.Close()
        heard = {}
        for word, path in files.items():
            with wave.open(path) as audio:
                recognizer = _recognizer(audio.getframerate())
                recognizer.AcceptWaveform(audio.readframes(audio.getnframes()))
                heard[word] = json.loads(recognizer.FinalResult())["text"]
    wrong = {word: text for word, text in heard.items() if text != word}
    if wrong:
        raise RuntimeError(f"misrecognised (said: heard): {wrong}")
    return f"synthetic voice recognised: {', '.join(COMMANDS)}"


def check_simulator():
    """Start a short simulation, check that its clock advances, and stop it."""
    import sim
    from sim.zmqremoteapi import ZMQRemoteAPI

    client = None
    try:
        client = ZMQRemoteAPI()  # has its own 5 s timeout
        # client.call would wait for up to a minute; give every call a deadline.
        sim.Object._callMethod = lambda target, name, *args: client.callEx(
            target, name, args, timeout=5
        )
        simulation = sim.scene.simulation
        stopped = sim.simulationState.stopped
        if simulation.state != stopped:
            raise RuntimeError("a simulation is already running; stop it first")

        def wait_until(condition, problem):
            deadline = time.monotonic() + 10
            while not condition():
                if time.monotonic() > deadline:
                    raise RuntimeError(problem)
                time.sleep(0.02)

        simulation.start()
        try:
            wait_until(lambda: simulation.state != stopped, "the simulation did not start")
            begin = simulation.time
            wait_until(lambda: simulation.time >= begin + 0.5, "the clock did not advance")
        finally:
            simulation.stop()
        wait_until(lambda: simulation.state == stopped, "the simulation did not stop")
        return f"CoppeliaSim {sim.app.productVersion}, simulation started, ran and stopped"
    except TimeoutError:
        raise RuntimeError(
            "CoppeliaSim did not answer within 5 s; is it running, with no dialog open?"
        ) from None
    finally:
        if client:
            client.cleanup()


def listen(seconds=15):
    """Print the commands heard through the microphone."""
    import sounddevice as sd

    recognizer = _recognizer(16000)
    print(f"Say {', '.join(COMMANDS)} (listening for {seconds} s)...")
    with sd.RawInputStream(samplerate=16000, channels=1, dtype="int16", blocksize=4000) as stream:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            data, _ = stream.read(4000)
            if recognizer.AcceptWaveform(bytes(data)):
                text = json.loads(recognizer.Result())["text"]
                if text:
                    print("  heard:", text)
    text = json.loads(recognizer.FinalResult())["text"]
    if text:
        print("  heard:", text)


CHECKS = {
    "imports": check_imports,
    "pose": check_pose,
    "webcam": check_webcam,
    "microphone": check_microphone,
    "sound": check_sound,
    "speech": check_speech,
    "simulator": check_simulator,
}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--skip", nargs="+", choices=CHECKS, default=[])
    parser.add_argument("--only", nargs="+", choices=CHECKS)
    parser.add_argument("--listen", action="store_true", help="try voice commands live")
    args = parser.parse_args()
    if args.listen:
        listen()
        return 0
    failures = 0
    for name in args.only or CHECKS:
        if name in args.skip:
            print(f"SKIP {name}")
            continue
        try:
            print(f"PASS {name}: {CHECKS[name]()}", flush=True)
        except Exception as error:
            failures += 1
            print(f"FAIL {name}: {error}", flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
