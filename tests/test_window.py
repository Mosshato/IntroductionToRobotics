import os
from dataclasses import replace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from nao_coach.core.events import Command, CommandGiven, EventBus, ExerciseChosen, Progress
from nao_coach.core.state_machine import State
from nao_coach.core.types import Observation
from nao_coach.ui.window import CoachWindow, draw


def observation():
    points = {"left_shoulder": (0.75, 0.5), "right_shoulder": (0.25, 0.25)}
    image = np.zeros((100, 200, 3), np.uint8)
    return Observation(0, 0, {"left_elbow": 171.6}, {"left_arm_raise": ("hips",)},
                       points, image, 0)


@pytest.fixture
def window():
    app = QApplication.instance() or QApplication([])
    given = []
    bus = EventBus()
    bus.subscribe(CommandGiven, lambda event: given.append(event.command))
    window = CoachWindow(bus, mirror=True)

    def click(button):
        given.clear()
        button.click()
        bus.dispatch()
        return given

    window.click_and_get = click
    yield window
    window.close()
    del app


def test_the_skeleton_is_mirrored_together_with_the_video():
    seen = observation()
    normal, mirrored = draw(seen, False, "info"), draw(seen, True, "info")
    assert normal[50, 150].any() and not normal[50, 50].any()
    assert mirrored[50, 50].any() and not mirrored[50, 150].any()
    assert not seen.image.any()  # the original frame stays untouched


def test_buttons_give_their_commands(window):
    window.show_progress(Progress(State.EXERCISE))
    assert window.click_and_get(window.pause) == [Command.PAUSE]
    assert window.click_and_get(window.next) == [Command.NEXT]
    window.show_progress(Progress(State.IDLE))
    assert window.click_and_get(window.begin) == [Command.BEGIN]


@pytest.mark.parametrize("state, again, pain", [
    (State.IDLE, True, False), (State.DEMO, True, True), (State.EXERCISE, True, True),
    (State.REST, True, True), (State.PAUSED, False, True),
    (State.EMERGENCY_STOP, False, False)])
def test_show_again_and_pain(window, state, again, pain):
    window.show_progress(Progress(state))
    assert window.click_and_get(window.show_again) == [Command.SHOW_AGAIN] * again
    assert window.click_and_get(window.pain) == [Command.PAIN] * pain


@pytest.mark.parametrize("state", list(State))
def test_stop_works_in_every_state(window, state):
    window.show_progress(Progress(state))
    assert window.click_and_get(window.stop) == [Command.STOP]


def test_after_a_stop_the_first_button_resets(window):
    window.show_progress(Progress(State.EMERGENCY_STOP))
    assert window.begin.text() == "Reset"
    assert window.click_and_get(window.begin) == [Command.RESET]


def test_correct_reps_and_attempts_are_shown_separately(window):
    window.show_progress(Progress(State.EXERCISE, "Raise", 1, 2, 6, 8, 10))
    assert window._reps.text() == "6"
    assert "Correct: 6 / 8 attempts" in window._attempts.text()
    assert "Target: 10 correct" in window._attempts.text()


def test_choosing_an_exercise():
    QApplication.instance() or QApplication([])
    bus, chosen = EventBus(), []
    bus.subscribe(ExerciseChosen, lambda event: chosen.append(event.name))
    window = CoachWindow(bus, True, {"a": "First", "b": "Second"}, "b")
    assert window.choice.currentText() == "Second"
    window.choice.setCurrentIndex(0)
    bus.dispatch()
    assert chosen == ["a"]
    for state in State:
        window.show_progress(Progress(state))
        assert window.choice.isEnabled() == (state in (State.IDLE, State.SUMMARY))


def test_the_hidden_side_is_not_drawn():
    seen = replace(observation(), near_side="left")
    image = draw(seen, False, "info", near_only=True)
    assert image[50, 150].any() and not image[25, 50].any()


def test_legs_are_drawn_only_when_the_exercise_needs_them():
    seen = replace(observation(), points={"left_knee": (0.75, 0.5)})
    assert not draw(seen, False, "info").any()
    assert draw(seen, False, "info", legs=True)[50, 150].any()


def test_hidden_angles_are_shown_as_hidden(window):
    window.show_progress(Progress(State.IDLE, angles=("left_elbow", "left_arm_raise")))
    window.show_observation(observation())
    assert window._angle_labels["left_elbow"].text() == "172°"
    assert window._angle_labels["left_arm_raise"].text() == "hidden"
