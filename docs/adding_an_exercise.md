# Adding an exercise

Add **one file** to `src/nao_coach/exercises/`. Nothing else has to change: the
registry imports every file in that folder whose name does not start with `_`.

All angles are in degrees. The specification has two separate halves:

- **The human:** what the user should do and which mistakes to correct. It uses
  body angles measured by the camera, and never mentions NAO's joints.
- **The robot:** how NAO shows it, with NAO's own joint names. The first keyframe
  must place all eight shoulder and elbow joints, because the arms are still in
  the pose of the previous exercise (a test checks this). Write the ideal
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
            "LShoulderRoll": angle, "RShoulderRoll": -angle,
            "LElbowYaw": 0, "RElbowYaw": 0, "LElbowRoll": -5, "RElbowRoll": 5}


@register_exercise("example_raise")
def example_raise() -> ExerciseSpec:
    return ExerciseSpec(
        display_name="Example raise",
        camera_view="front",
        # The human
        needs=["left_arm_raise", "right_arm_raise"],
        rep_signals=lambda body: (body["left_arm_raise"], body["right_arm_raise"]),
        rep_thresholds=RepThresholds(bottom=30, attempt=45, top=75),
        target_angle=90,
        form_rules=[
            FormRule(
                name="uneven_arms",
                is_wrong=lambda body: abs(body["left_arm_raise"]
                                          - body["right_arm_raise"]) > 15,
                message="Raise both arms to the same height.",
                priority=1,
                invalidates_rep=True,  # the default, so it can be left out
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
| `rep_signals` | body angles -> one number per arm or leg that must do the work, growing with the effort |
| `rep_thresholds` | a repetition starts when any signal rises above `bottom` and ends when all are back; all must pass `top` together. If only `attempt` was passed, it is incomplete |
| `target_angle` | how far the user should go, on the scale of `rep_signals`. NAO says so if its own demonstration goes less far, or clearly further |
| `form_rules` | mistakes; priority 1 is the most important |
| `incomplete_rep` | what to say after an incomplete repetition |
| `robot_keyframes` | NAO's poses and the seconds to reach each one |
| `start_position` | optional; completes "Start with ...". The default is "your arms down" |
| `incomplete_return` | optional; what to say if the user goes up again without returning to `bottom`. Such a movement does not count |
| `robot_signal` | NAO's joint angles -> the same scale as `rep_signals` |

## Which repetitions count

A repetition counts only if it was complete and no rule with
`invalidates_rep=True` (the default) was broken in it. A mistake must last
`mistake_frames` frames in a row (in `config.yaml`), so one noisy frame does not
matter. It is then remembered until the repetition ends, even if the user fixes
it. NAO then says "Not counted: " followed by the rule's `message`, or only "Not
counted." if the user just heard that message.

- Set `invalidates_rep=False` for a mistake that NAO should only correct.
- Make `is_wrong` false where the rule makes no sense. For example, lateral
  raises check an elbow only while its arm is raised above 40 degrees.

## Body angles

Available now, listed in `ANGLE_POINTS` in `src/nao_coach/vision/angles.py`:

| Angle | Meaning |
|---|---|
| `left_arm_raise`, `right_arm_raise` | 0 = arm along the body, 90 = shoulder height |
| `left_elbow`, `right_elbow` | 180 = straight arm |
| `near_arm_raise`, `near_elbow` | the same, for the arm nearest the camera |
| `near_knee` | angle at the knee nearest the camera; 180 is a straight leg. Needs hip, knee and ankle |
| `near_torso_lean` | torso against the vertical; 0 is upright. Needs shoulder and hip, and a level camera |

Left and right are the user's own, also when the preview is mirrored.

For an exercise in side view, use only the `near_` angles in `needs`. They exist
only while the user stands sideways. Until then nothing is counted, and NAO says
which way to turn. The other arm is hidden, so it is neither judged nor drawn. An
exercise that needs an angle that is not listed yet has to add it there; that is
the only reason to touch another file.

`src/nao_coach/exercises/` has real exercises, with the reason for each
threshold: `lateral_raise.py`, `overhead_press.py` and `biceps_curl.py`.
`tests/test_adding_an_exercise.py` runs the example above, so it always works.
