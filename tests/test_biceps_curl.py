"""Counting and form rules of biceps curls, on synthetic angles."""

import math
from dataclasses import replace

import pytest
from conftest import SyntheticSet

from nao_coach.coaching.tracker import reposition_message
from nao_coach.exercises import load_exercises

SPEC = load_exercises()["biceps_curl"]
SHORT = "Not counted: bring your hand all the way up to your shoulder."
DRIFT = "Keep your elbow close to your body."
STRETCH = "Stretch your arm fully before the next curl."


def body(bend, drift=8.0):
    return {"near_elbow": 180.0 - bend, "near_arm_raise": drift}


def move(start, end, seconds=1.3, drift=8.0):
    frames = int(seconds * 30)
    for i in range(frames + 1):
        part = (1 - math.cos(math.pi * i / frames)) / 2
        yield body(start + (end - start) * part, drift)


def curl(top=130, drift=8.0):
    return [*move(12, top, drift=drift), *move(top, 12, drift=drift)]


def play(*movements, spec=SPEC):
    return SyntheticSet(spec).play(*movements)


def test_correct_repetitions_count():
    session = play(*[curl() for _ in range(5)])
    assert session.result == (5, 5)
    assert session.said == []


def test_not_high_enough():
    session = play(curl(85))
    assert session.result == (0, 1)
    assert session.said == [SHORT]


def test_not_stretched_between_curls():
    session = play(move(12, 130), move(130, 60), move(60, 130), move(130, 12), curl())
    assert session.result == (1, 2)
    assert session.said[0] == STRETCH
    assert dict(session.tracker.invalid_reps) == {"incomplete_return": 1}


def test_a_small_dip_at_the_top_is_not_a_new_curl():
    assert play(move(12, 130), move(130, 95), move(95, 130), move(130, 12)).result == (1, 1)


def test_the_return_is_judged_only_if_the_exercise_asks_for_it():
    movements = [move(12, 130), move(130, 60), move(60, 130), move(130, 12)]
    session = play(*movements, spec=replace(SPEC, incomplete_return=None))
    assert session.result == (1, 1)


def test_the_elbow_drifts_from_the_body():
    session = play(curl(drift=45))
    assert session.result == (0, 1)
    assert session.said == [DRIFT, "Not counted."]


def test_a_swinging_arm_that_hangs_down_is_no_mistake():
    session = play([body(12, drift=45)] * 60)
    assert session.result == (0, 0)
    assert session.said == []


def test_a_drift_corrected_during_the_repetition():
    frames = [a | {"near_arm_raise": 45} if 25 <= i < 35 else a
              for i, a in enumerate(curl())]
    assert play(frames).result == (0, 1)


def test_a_glitch_does_not_matter():
    frames = [a | {"near_arm_raise": 90} if i == 40 else a for i, a in enumerate(curl())]
    session = play(frames)
    assert session.result == (1, 1)
    assert session.said == []


def test_a_bad_repetition_followed_by_a_good_one():
    assert play(curl(85), curl()).result == (1, 2)


def test_curls_do_not_count_while_the_user_is_not_sideways():
    # The angles of the near arm do not exist then.
    session = play([{"left_elbow": 180 - a["near_elbow"]} for a in curl()])
    assert session.result == (0, 0)
    assert not session.updates[-1].sure


@pytest.mark.parametrize("turn, expected", [
    (0, "Turn to your right, until your left side"),
    (40, "Turn further to your right, until your left side"),
    (140, "Turn back a little to your left, until your left side"),
    (-40, "Turn further to your left, until your right side"),
    (-140, "Turn back a little to your right, until your right side"),
])
def test_which_way_to_turn(turn, expected):
    missing = {name: ("side view",) for name in SPEC.needs}
    message = reposition_message(SPEC.needs, missing, True, turn)
    assert message == f"{expected} faces the camera."
