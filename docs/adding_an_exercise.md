# Adding an exercise

Add **one file** to `src/nao_coach/exercises/`. Nothing else has to change: the
registry imports every file in that folder whose name does not start with `_`.

All angles are in degrees. The specification has two separate halves:

- **The human:** what the user should do and which mistakes to correct. It uses
  body angles measured by the camera, and never mentions NAO's joints.
- **The robot:** how NAO shows it, with NAO's own joint names. Write the ideal
  movement. If a joint cannot go that far, it stops at its limit and NAO tells
  the user that their target is higher.

## Complete example

Save this as `src/nao_coach/exercises/example_raise.py`:

```python
from nao_coach.exercises import (
    ExerciseSpec, FormRule, IncompleteRep, Keyframe, RepThresholds, register_exercise,
)


def raised(angle):
    """NAO with both arms raised sideways by `angle` degrees."""
    return {"LShoulderPitch": 90, "RShoulderPitch": 90,
            "LShoulderRoll": angle, "RShoulderRoll": -angle}


@register_exercise("example_raise")
def example_raise() -> ExerciseSpec:
    return ExerciseSpec(
        display_name="Example raise",
        camera_view="front",
        # The human
        needs=["left_arm_raise", "right_arm_raise"],
        rep_signal=lambda body: min(body["left_arm_raise"], body["right_arm_raise"]),
        rep_thresholds=RepThresholds(bottom=30, attempt=45, top=75),
        target_angle=90,
        form_rules=[
            FormRule(
                name="uneven_arms",
                is_wrong=lambda body: abs(body["left_arm_raise"]
                                          - body["right_arm_raise"]) > 15,
                message="Raise both arms to the same height.",
                priority=1,
            ),
        ],
        incomplete_rep=IncompleteRep("Raise your arms higher.", priority=2),
        # The robot
        robot_keyframes=[
            Keyframe(raised(10), seconds=1.5),
            Keyframe(raised(90), seconds=2),
            Keyframe(raised(10), seconds=2),
        ],
        robot_signal=lambda joints: joints["LShoulderRoll"],
    )
```

NAO's shoulder stops at 76 degrees, so NAO shows 76 and says: "I can only reach
76 degrees. Your target is 90 degrees, so go further than I do."

Check that it was found:

    .venv\Scripts\python -m nao_coach --list-exercises

## Fields

| Field | Meaning |
|---|---|
| `display_name` | name shown to the user |
| `camera_view` | `"front"` or `"side"`: where the user stands |
| `needs` | body angles that must be visible; otherwise NAO asks the user to move |
| `rep_signal` | body angles -> one number that grows with the effort |
| `rep_thresholds` | from `bottom` to `top` and back is one repetition; turning back between `attempt` and `top` is an incomplete one |
| `target_angle` | how far the user should go, on the scale of `rep_signal` |
| `form_rules` | mistakes; priority 1 is the most important |
| `incomplete_rep` | what to say after an incomplete repetition |
| `robot_keyframes` | NAO's poses and the seconds to reach each one |
| `robot_signal` | NAO's joint angles -> the same scale as `rep_signal` |

## Body angles

Available now, listed in `ANGLE_POINTS` in `src/nao_coach/vision/angles.py`:

| Angle | Meaning |
|---|---|
| `left_arm_raise`, `right_arm_raise` | 0 = arm along the body, 90 = shoulder height |
| `left_elbow`, `right_elbow` | 180 = straight arm |

Left and right are the user's own, also when the preview is mirrored. An
exercise that needs an angle that is not listed yet has to add it there; that is
the only reason to touch another file.

`src/nao_coach/exercises/lateral_raise.py` is a complete real exercise, with the
reason for each threshold.
`tests/test_adding_an_exercise.py` runs the example above, so it always works.
