# NAO Adaptive Exercise Coach

Master's project for Introduction to Robotics (solo). A simulated NAO in
CoppeliaSim demonstrates exercises, watches the user through a webcam, counts
repetitions and corrects form in real time. Everything is in English.

## Status
Stage 5 (partial squats, balance and falls) confirmed. Stage 6 not started: wait
for the user to ask for it. Work stage by
stage: run the tests, say what to check manually, then stop until the user
confirms.

## Commands (PowerShell, from the repository root)
    powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
    .venv\Scripts\python scripts\check_env.py
    .venv\Scripts\python scripts\check_env.py --skip simulator
    .venv\Scripts\python scripts\check_env.py --listen

    .venv\Scripts\python -m pytest                       # no simulator, webcam or internet
    .venv\Scripts\python -m nao_coach --robot fake       # webcam, no CoppeliaSim
    .venv\Scripts\python -m nao_coach --video recordings\NAME.mp4   # clip as the user
    .venv\Scripts\python scripts\record_clip.py NAME --seconds 30   # into recordings\
    .venv\Scripts\python scripts\analyze_clip.py recordings\NAME.mp4 --exercise biceps_curl
    .venv\Scripts\python -m nao_coach --list-exercises

With CoppeliaSim open:

    .venv\Scripts\python -m nao_coach --check            # startup check only
    .venv\Scripts\python -m nao_coach
    .venv\Scripts\python scripts\build_scene.py --force   # rebuild the scene
    .venv\Scripts\python scripts\inspect_robot.py         # joints and sensors
    .venv\Scripts\python scripts\check_balance.py --demos 20 --topple   # squats, then a fall
    .venv\Scripts\python scripts\move_arms.py             # needs scenes\nao_coach.ttt open

Change `requirements.in`, then regenerate the pinned `requirements.txt`:

    uv pip compile requirements.in --python-version 3.12 --python-platform windows -o requirements.txt

## Architecture
`src/nao_coach/`; packages are added when they get real content.
- `main.py` startup and modes; `config.py` reads `config.yaml` and `.env`.
- `core/`: `interfaces.py` (what each module must do), `types.py`, `events.py`
  (event bus), `state_machine.py`, `coach.py` (runs the session), `log.py`.
- `exercises/`: `_spec.py`, `_registry.py`, and one file per exercise.
- `robot/`: `threaded.py` (one thread owns the connection; queue, stop,
  heartbeat), `balance.py` (tilt and falls from NAO's sensors), `motion.py`
  (smooth movement and accuracy), `coppelia.py` and `fake.py` (only connect and
  exchange angles and sensors), `simulator.py` (ZMQ calls with timeouts),
  `demonstration.py` (fits an exercise to NAO's limits), `nao.py`.
- `vision/`: `sources.py` (webcam or clip, own threads), `pose.py` (MediaPipe,
  confidence, smoothing), `angles.py` (body angles), `orientation.py` (which way
  the user is turned), `smoothing.py`.
- `coaching/`: `rep_counter.py`, `tracker.py` (one set: reps, mistakes, which
  correction to give). Only angles and an ExerciseSpec, no camera or robot.
- `audio/speech.py` (own thread), `ui/window.py` (PySide6; only displays and
  publishes commands), `evaluation/latency.py`.
- Still to come: other sensors, planner, voice commands, music.

Rules:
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
- `scenes/nao_coach.ttt` is generated by `scripts/build_scene.py`. Change the
  script, not the scene by hand.
- NAO.ttm contains a `JointRecorder` script that replays a demo and sets every
  joint on every step, overriding our commands (measured). It is disabled in our
  scene. The model's other script only sets colours and stays enabled.
- A remote API call takes about 50 ms while the simulation runs (one step) and
  longer when it is stopped. Batch reads and writes for many joints into one
  `sim.self.executeString(lua)` call. Real-time mode is fast enough for smooth
  arm motion, so stepping is not needed so far.
- NAO stands without a fixed torso, also while squatting (numbers in
  `docs/sensors.md`). Hip -k/2, knee k, ankle -k/2 keeps the torso upright.
- `build_scene.py` adds the official gyroscope and accelerometer to the torso.
  Their scripts only show values in a window, so they are changed to publish them
  in `customData.reading`, and the window code is removed: when the simUI plugin
  failed to load, it suspended the simulation in the middle of a demo. Load models that have a window only while the
  simulation is stopped: during a simulation the remote API blocked (measured).
- Falls are detected from the gyroscope, accelerometer and foot sensors, never
  from the simulator's exact pose; that is only used in `check_balance.py`. After
  a fall the state is EMERGENCY_STOP, and Reset restarts the simulation, which
  puts NAO back on its feet. If the legs are bent when a new movement starts, NAO
  first stands up slowly.
- NAO's squat depth and the user's target are separate values in
  `partial_squat.py` (95 and 80 degrees). NAO goes to 95 because at 100 the balance
  alarm stopped 3 of 20 demos; do not loosen the alarm to go deeper. NAO tells the
  user when they need not go as deep. "Show again" replays the demo and keeps the count of the
  set; "I feel pain" ends the session like Stop.
- Use `time.perf_counter()` for frame times and latency. `time.monotonic()` only
  advances every 15 ms on this Windows, so two frames could get the same time,
  which stopped the camera once.
- With the arms down, turn ElbowYaw to -90 (left) / +90 (right) before bending
  the elbows; at 0 the forearms hit the body.
- ShoulderRoll stops at 76 degrees, so NAO shows a 90 degree lateral raise only
  up to 76 and says so.
- CoppeliaSim Edu reopens its Registration window from time to time, which stops
  the remote API until it is closed. This is a risk for the live demo.
- All angles outside `coppelia.py` are in degrees.
- `target_angle` belongs to the human, joint limits to the robot. Keyframes
  describe the ideal movement; `demonstration.py` clamps them and tells the user
  when NAO cannot reach the target.
- Lag while moving is only reported (tolerance 20 degrees; about 12 measured).
  Accuracy (2 degrees) is judged once the joints have stood still for 0.2 s.
- The "stop" command stops the robot in every state, overtakes other events and
  leads to EMERGENCY_STOP. Only "reset" leaves that state. "begin" also resumes
  from PAUSED.
- CoppeliaSim drops a client after about 10 s of silence, so the robot thread
  reads the robot every 2 s when idle.
- After a lost connection the session ends; there is no automatic reconnect.
- The main loop is a 5 ms Qt timer: newest observation, decide, then draw.
- Body angles are measured in the image plane, on the image as it was captured.
  Only the preview is mirrored, so left and right are always the user's own. If a
  camera mirrors its own image, set `camera.input_is_mirrored`.
- Arm raise is measured against the torso line, so it needs both shoulders and hips.
- When needed body points are hidden for `unsure_frames`, counting and correcting
  stop, the movement in progress is dropped, and NAO asks the user to move.
- A rep lasts from arms down to arms down: it starts with either arm and ends
  when both are down; both must reach the top together. "Too low" can only be
  judged at the end.
- Only correct reps count towards the target; attempts are shown separately. A
  confirmed mistake is remembered until the rep ends and makes it invalid, unless
  its rule has `invalidates_rep=False`. The logic is in `coaching/tracker.py` and
  knows no specific exercise.
- Side view: the turn comes from the 3D shoulder landmarks. The user is sideways
  within 30 degrees of 90, until more than 45 away. Either side may face the
  camera. The `near_` angles exist only then, so the normal "not visible" logic
  also stops counting until the user has turned.
- An overhead press is measured per arm as the smaller of arm raise and elbow
  angle, so it needs a raised upper arm and a straight elbow.
- The exercise is chosen in the window, only between workouts. `session.exercise`
  in `config.yaml` is the one selected at the start.
- CoppeliaSim's "Standing Bill" is useful for synthetic side view clips. From the
  front MediaPipe often takes him for someone seen from behind.
- "Not counted" is always said, also during the cooldown, but the reason is left
  out if the user heard it in the same rep or within the cooldown.
- Latency is measured from the frame's arrival in the program to the decision. It
  does not include the delay inside the camera.
- The app asks Windows to keep the screen on (SetThreadExecutionState). With the
  screen off, drawing blocked the main loop for about 0.5 s at a time (measured).
  Never measure latency while the screen is off or locked.
- Speech uses the Windows voice (SAPI) directly through pywin32, in its own
  thread, so that "stop" can interrupt a sentence. This replaced pyttsx3.
- NAO's eyes are the meshes named NAO_EYES and NAO_EYES_LIGHT. Green: good,
  yellow: a mistake, red: cannot see the user, or stopped.
- A clip is a still image until a set starts, and plays from the beginning in
  each set.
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
