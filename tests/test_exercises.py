import pytest
from conftest import make_spec

from nao_coach.exercises import RepThresholds, _registry, load_exercises, register_exercise
from nao_coach.robot.demonstration import prepare_demonstration
from nao_coach.robot.nao import REFERENCE_LIMITS


@pytest.fixture(autouse=True)
def empty_registry(monkeypatch):
    load_exercises()
    real = dict(_registry._registry)
    monkeypatch.setattr(_registry, "_registry", {})
    return real


def test_register_and_load():
    spec = make_spec()
    register_exercise("dummy")(lambda: spec)
    assert _registry._registry == {"dummy": spec}


def test_two_exercises_cannot_share_a_name():
    register_exercise("dummy")(make_spec)
    with pytest.raises(ValueError, match="dummy"):
        register_exercise("dummy")(make_spec)


def test_an_exercise_must_return_a_specification():
    with pytest.raises(TypeError, match="ExerciseSpec"):
        register_exercise("dummy")(lambda: None)


@pytest.mark.parametrize("changes", [
    {"camera_view": "back"}, {"robot_keyframes": []}, {"target": 50}, {"needs": []},
])
def test_bad_specifications_are_refused(changes):
    with pytest.raises(ValueError):
        make_spec(**changes)


def test_thresholds_need_a_gap():
    with pytest.raises(ValueError):
        RepThresholds(bottom=50, attempt=50, top=60)


ARM_JOINTS = {f"{side}{joint}" for side in "LR"
              for joint in ("ShoulderPitch", "ShoulderRoll", "ElbowYaw", "ElbowRoll")}


def test_every_demonstration_starts_by_placing_the_whole_arm(empty_registry):
    # Otherwise the arms would keep part of the previous exercise's pose.
    for name, spec in empty_registry.items():
        assert ARM_JOINTS <= set(spec.robot_keyframes[0].joints), name


def test_nao_says_when_the_curl_goes_further_than_its_elbow(empty_registry):
    demo = prepare_demonstration(empty_registry["biceps_curl"], REFERENCE_LIMITS)
    assert demo.notice == ("I can only reach 88 degrees. Your target is 130 degrees, "
                           "so go further than I do.")


def test_nao_can_show_a_full_press(empty_registry):
    demo = prepare_demonstration(empty_registry["overhead_press"], REFERENCE_LIMITS)
    assert demo.notice is None


def test_every_real_exercise_can_be_demonstrated(empty_registry):
    for name, spec in empty_registry.items():
        demo = prepare_demonstration(spec, REFERENCE_LIMITS)
        assert demo.shown_angle > spec.rep_thresholds.bottom, name
