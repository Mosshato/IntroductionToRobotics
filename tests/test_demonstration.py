from conftest import make_spec

from nao_coach.exercises import RepThresholds
from nao_coach.robot.demonstration import prepare_demonstration
from nao_coach.robot.nao import REFERENCE_LIMITS


def test_nao_stops_at_its_limit_and_says_so():
    demo = prepare_demonstration(make_spec(shoulder=90, target=90), REFERENCE_LIMITS)
    assert demo.keyframes[0].joints == {"LShoulderRoll": 76, "RShoulderRoll": -76}
    assert demo.shown_angle == 76
    assert "76 degrees" in demo.notice and "90 degrees" in demo.notice


def test_the_human_target_is_not_changed_by_the_robot():
    spec = make_spec(shoulder=90, target=90)
    prepare_demonstration(spec, REFERENCE_LIMITS)
    assert spec.target_angle == 90
    assert spec.robot_keyframes[0].joints["LShoulderRoll"] == 90


def test_no_notice_when_nao_reaches_the_target():
    demo = prepare_demonstration(make_spec(shoulder=70, target=70), REFERENCE_LIMITS)
    assert demo.notice is None


def test_nao_says_when_it_goes_further_than_the_user_needs_to():
    spec = make_spec(shoulder=70, target=50,
                     rep_thresholds=RepThresholds(bottom=10, attempt=20, top=40))
    demo = prepare_demonstration(spec, REFERENCE_LIMITS)
    assert demo.notice == ("You do not need to go as deep as I do. "
                           "Your target is 50 degrees.")


def test_notice_even_if_the_keyframes_stay_within_the_limits():
    demo = prepare_demonstration(make_spec(shoulder=60, target=90), REFERENCE_LIMITS)
    assert "60 degrees" in demo.notice
