# NAO sensors

Source: the official `NAO.ttm` from CoppeliaSim 4.11.0 rev2, listed and read with
`scripts/inspect_robot.py`.

- **Native**: part of the model.
- **Added**: an official CoppeliaSim sensor model that `scripts/build_scene.py`
  attaches to NAO.
- **Missing**: not in the model. The last column says how Stage 6 plans to
  provide it, either added to the scene or substituted.

| Sensor | Status | Details | Decision it will influence | Plan |
|---|---|---|---|---|
| Joint encoders | Native | position of all 40 joints | error between commanded and reached position | use as is |
| Foot force sensors | Native | 8: `LFsrFL`, `LFsrFR`, `LFsrRL`, `LFsrRR` and the same with `R` | stability and fall detection | in use, see below |
| Cameras | Native | 2, both named `vision`, 640x480, at 0.525 m and 0.479 m | image from the scene | the webcam replaces the camera that sees the user |
| Sonar | Missing | no proximity sensors in the model | distance to the person, in POSITIONING | add to the scene |
| Gyroscope | Added | `GyroSensor.ttm`, at the origin of the torso shape | stability and fall detection | in use, see below |
| Accelerometer | Added | `Accelerometer.ttm`, same place | stability and fall detection | in use, see below |
| Foot bumpers | Missing | | stop on contact | add to the scene |
| Head touch | Missing | | selection and confirmation | substitute: UI button |
| Hand touch | Missing | | selection and confirmation | substitute: UI button |
| Chest button | Missing | | pause | substitute: UI button |
| Microphones | Missing | | begin, stop, pause, next | substitute: laptop microphone |

## Notes
- The cameras use explicit handling: they only update after `handleSensor()`.
- Standing still, the eight foot sensors added up to 48.7 N and 47.8 N in two
  runs. Single sensors vary a lot between runs (one read -0.19 N), so use sums
  and filtering, not one sensor.

# Balance

`robot/balance.py` reads the gyroscope, the accelerometer and the eight foot
sensors together with the joints, once per simulation step (50 ms) while NAO
moves and every 2 s while it is idle. Axes: x forward, y left, z up. Standing
still, the accelerometer reads (0.1, 0, -9.8) m/s2.

The tilt of the torso comes from both torso sensors: the gyroscope for fast
changes, the accelerometer for the slow average (complementary filter, 0.5 s).
NAO has lost its balance when one of these is true:

| Sign | Limit | Largest value in the 20 demos |
|---|---|---|
| estimated torso tilt | more than 15 deg | 1.23 deg |
| turning speed, 2 readings in a row | more than 60 deg/s | not logged; 1.3 deg/s in a separate squat to 80 deg |
| foot force, 2 readings in a row | less than half of the weight | never below 43 of about 48 N |

It then stops the movement, turns the eyes red and tells the user. Reset restarts
the simulation, which puts NAO back on its feet.

## Measured: 20 squat demonstrations in a row

`scripts/check_balance.py --demos 20`, free balance (torso not fixed),
one shallow squat (knee 40 deg) and one deeper squat (knee 95 deg) per demo. The
exact pose from the simulator is used here only to check the sensors.

| | Result |
|---|---|
| Falls | 0 of 20 |
| Stopped by the balance alarm | 0 |
| Largest real torso tilt | 0.30 deg |
| Hips lowered | 66 mm |
| Largest lift of a foot corner | 0.12 mm |
| Feet slid, worst demo | 4.6 mm |
| Feet slid, all 20 demos (301 s) | 84.2 mm |
| Feet slid, standing still for 10 s | 3.7 mm |
| Joint error once settled | at most 1.15 deg |

The feet also creep at a similar rate while NAO stands still, so most of the
sliding comes from the contact simulation and not from the squat.

How the depth was chosen: the same 20 demos at other depths.

| Knee | Hips lowered | Stopped by the balance alarm |
|---|---|---|
| 80 deg | 47 to 48 mm | 0 of 20 |
| 95 deg (used) | 66 mm | 0 of 20 |
| 100 deg | 73 mm | 3 of 20 |

In those three demos the foot sensors read 0 N for a moment, while the real tilt
stayed below 0.5 deg up to the alarm. Whether NAO would have fallen without the
stop was not measured. The alarm was not made less sensitive to pass deeper squats.

A fall on purpose (both ankles to -40 deg in 0.5 s): the alarm came 0.50 s after
the push began, at a real tilt of 22 deg. NAO could move again 3.4 s after Reset.

# Arm joints and limits

| Joint | Left (deg) | Right (deg) |
|---|---|---|
| ShoulderPitch | -119.5 to 119.5 | -119.5 to 119.5 |
| ShoulderRoll | -18.0 to 76.0 | -76.0 to 18.0 |
| ElbowYaw | -119.5 to 119.5 | -119.5 to 119.5 |
| ElbowRoll | -88.5 to -2.0 | 2.0 to 88.5 |
| WristYaw | -104.5 to 104.5 | -104.5 to 104.5 |

Run `scripts/inspect_robot.py` for the legs and the head. All angles 0 means
standing with the arms pointing forward.
