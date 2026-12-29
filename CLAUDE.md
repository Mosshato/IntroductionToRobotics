# NAO Adaptive Exercise Coach

Master's project for Introduction to Robotics (solo). A simulated NAO in
CoppeliaSim demonstrates exercises, watches the user through a webcam, counts
repetitions and corrects form in real time. Everything is in English.

## Status
Stage 0 (setup) complete. Next: Stage 1 (NAO in simulation). Work stage by stage: run the tests, say what to
check manually, then stop until the user confirms.

## Commands (PowerShell, from the repository root)
    powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
    .venv\Scripts\python scripts\check_env.py
    .venv\Scripts\python scripts\check_env.py --skip simulator
    .venv\Scripts\python scripts\check_env.py --listen

Change `requirements.in`, then regenerate the pinned `requirements.txt`:

    uv pip compile requirements.in --python-version 3.12 --python-platform windows -o requirements.txt

## Architecture (planned, built from Stage 2)
`src/nao_coach/` with core, robot, sensors, vision, exercises, coaching,
planner, audio, ui and evaluation; plus `scenes/`, `tests/`, `docs/`, `scripts/`.
- Modules communicate through interfaces and events. vision knows nothing about
  CoppeliaSim; exercises know nothing about the webcam.
- One thread owns the ZMQ client; others send it commands through a queue.
- Camera, speech and Gemini never block the main loop. Process the newest frame.
- Everything also runs with a FakeRobot and a recorded video.
- A new exercise is ONE new file in `exercises/`, discovered automatically.
- Form rules run locally. Gemini is only used for the workout plan.

## Decisions
- Python 3.12: required by the CoppeliaSim client and supported by MediaPipe.
- Simulator: CoppeliaSim Edu 4.11.0 rev2 (reports 4.11.0.2), installed in
  `C:\Program Files\CoppeliaRobotics\CoppeliaSimEdu`. It includes
  `models\robots\mobile\NAO.ttm`.
- Client: `coppeliasim-python` 4.11.0.post2 (ZeroMQ remote API version 2,
  `import sim`, port 24020), which the 4.11 manual recommends. The version 1
  client is deprecated; use it only if a real test fails, and record why here.
- Stepping in the version 2 client (measured on 4.11.0.2): from top-level code,
  `setStepping(True)` and `step()` do not hold the simulation; the clock keeps
  running. Inside a callback registered with
  `registerCallback('sysCall_thread', f, True)` each `step()` advances exactly
  one 0.05 s step and the clock waits between steps. Follow
  `programming\zmqRemoteApi-2\examples\simpleExample2.py`.
- The live coach uses normal real-time simulation, unless Stage 1 shows that
  stepping is needed.
- An open dialog in CoppeliaSim can stop the remote API from answering. Every
  simulator call needs a timeout (`client.callEx(..., timeout=5)`) that ends in
  a clear error; plain `client.call` waits for up to a minute.
- The scene is our own, built from the official `NAO.ttm`. Never commit or reuse
  the lab scene.
- If OpenCV or NumPy causes problems with MediaPipe, pin an older stable
  version; do not add workarounds.
- Install only `opencv-contrib-python` (a MediaPipe dependency), never
  `opencv-python` as well: both provide `cv2`.
- Voice commands use Vosk, behind an interface so it can be replaced. The words
  are begin, stop, pause and next: "begin" replaces "start", which was not
  recognised in the first live test. Test with the user's real voice in Stage 6.
- "stop" must always work and takes priority over everything else. Every voice
  command has an equivalent button in the UI.

## Working rules
- Do not guess APIs, versions, paths or joint names. Check the official docs and
  inspect the real scene.
- Do not claim something works unless it was run. Separate automatic results
  from what the user must check. Never invent numbers.
- Ask before any system-level installation. Prefer the simple solution.

## Git rules
- Commit in small, logical steps. Push at the end of a stage, only after the
  user confirms it. Never force-push or rewrite pushed history.
- Author and committer: the identity in this repository's local Git config.
- No AI attribution in commits, pull requests, code or docs: no co-author
  trailers and no "generated with" lines (`.claude/settings.json` disables them).
- Before each push, check the author and full message of every new commit, and
  that no secrets are included.
- Never commit .env, API keys, .venv, music, webcam recordings or large
  generated files.
