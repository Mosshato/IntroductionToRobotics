# NAO sensors

Source: the official `NAO.ttm` from CoppeliaSim 4.11.0 rev2, listed and read with
`scripts/inspect_robot.py`. Nothing has been added to the model yet.

- **Native**: part of the model.
- **Missing**: not in the model. The last column says how Stage 6 plans to
  provide it, either added to the scene or substituted.

| Sensor | Status | Details | Decision it will influence | Plan |
|---|---|---|---|---|
| Joint encoders | Native | position of all 40 joints | error between commanded and reached position | use as is |
| Foot force sensors | Native | 8: `LFsrFL`, `LFsrFR`, `LFsrRL`, `LFsrRR` and the same with `R` | stability and fall detection | use as is |
| Cameras | Native | 2, both named `vision`, 640x480, at 0.525 m and 0.479 m | image from the scene | the webcam replaces the camera that sees the user |
| Sonar | Missing | no proximity sensors in the model | distance to the person, in POSITIONING | add to the scene |
| Gyroscope | Missing | | stability and fall detection | add to the scene |
| Accelerometer | Missing | | stability and fall detection | add to the scene |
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
