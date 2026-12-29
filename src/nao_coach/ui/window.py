"""The window: video with skeleton, repetitions, angles, state and buttons."""

from collections.abc import Mapping

import cv2
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QImage, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QComboBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from nao_coach.core.events import (
    Command, CommandGiven, EventBus, ExerciseChosen, Progress,
)
from nao_coach.core.state_machine import ACTIVE, State
from nao_coach.core.types import Observation

BONES = [
    ("left_wrist", "left_elbow"), ("left_elbow", "left_shoulder"),
    ("right_wrist", "right_elbow"), ("right_elbow", "right_shoulder"),
    ("left_shoulder", "right_shoulder"), ("left_hip", "right_hip"),
    ("left_shoulder", "left_hip"), ("right_shoulder", "right_hip"),
    ("left_hip", "left_knee"), ("left_knee", "left_ankle"),
    ("right_hip", "right_knee"), ("right_knee", "right_ankle"),
]
LEG_POINTS = ("knee", "ankle")
CAN_SHOW_AGAIN = (State.IDLE, State.DEMO, State.EXERCISE, State.REST, State.SUMMARY)
COLORS = {"info": "#d7dce2", "good": "#4cd97b", "warning": "#ffc933", "problem": "#ff6b5e"}
BGR = {name: tuple(int(color[i:i + 2], 16) for i in (5, 3, 1))
       for name, color in COLORS.items()}
STYLE = """
    QWidget { background: #16191d; color: #e8ebee; font-size: 16px; }
    QPushButton { background: #2b3138; border: 0; border-radius: 6px; padding: 11px; }
    QComboBox { background: #2b3138; border: 0; border-radius: 6px; padding: 10px; }
    QComboBox:disabled { color: #6b737c; background: #1f2328; }
    QPushButton:hover { background: #3a424b; }
    QPushButton:disabled { color: #6b737c; background: #1f2328; }
    QPushButton#stop { background: #b3261e; font-weight: bold; }
    QPushButton#stop:hover { background: #d3362c; }
"""


def draw(observation: Observation, mirror: bool, level: str, near_only: bool = False,
         legs: bool = False):
    """The frame with its skeleton, as shown to the user. Measuring has already
    happened on the original frame, so mirroring cannot swap left and right.
    `near_only` leaves out the side that is hidden behind the body; `legs` adds the
    knees and feet."""
    image = cv2.flip(observation.image, 1) if mirror else observation.image.copy()
    height, width = image.shape[:2]
    points = {name: (round((1 - x if mirror else x) * width), round(y * height))
              for name, (x, y) in observation.points.items()
              if (not near_only or observation.near_side is None
                  or name.startswith(observation.near_side))
              and (legs or not name.endswith(LEG_POINTS))}
    for start, end in BONES:
        if start in points and end in points:
            cv2.line(image, points[start], points[end], BGR[level], 4, cv2.LINE_AA)
    for point in points.values():
        cv2.circle(image, point, 6, (255, 255, 255), -1, cv2.LINE_AA)
    return image


class CoachWindow(QWidget):
    def __init__(self, bus: EventBus, mirror: bool,
                 exercises: Mapping[str, str] | None = None, chosen: str | None = None):
        super().__init__()
        self._bus = bus
        self._mirror = mirror
        self._level = "info"
        self._shown_angles: tuple[str, ...] = ()
        self.setWindowTitle("NAO Exercise Coach")
        self.setStyleSheet(STYLE)
        self.resize(1100, 680)

        self._video = QLabel("Waiting for the camera...")
        self._video.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._video.setMinimumSize(640, 480)
        self._video.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self._message = QLabel()
        self._message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._message.setWordWrap(True)
        self._message.setMinimumHeight(84)
        self._state = QLabel()
        self.choice = QComboBox()
        for name, display_name in (exercises or {}).items():
            self.choice.addItem(display_name, name)
        self.choice.setCurrentIndex(self.choice.findData(chosen))
        self.choice.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.choice.currentIndexChanged.connect(
            lambda _: self._bus.publish(ExerciseChosen(self.choice.currentData())))
        self._exercise = QLabel()
        self._reps = QLabel()
        self._reps.setStyleSheet("font-size: 84px; font-weight: bold;")
        self._attempts = QLabel()
        self._set = QLabel()
        self._angles = QGridLayout()
        self._angle_labels: dict[str, QLabel] = {}

        self.begin = self._button("Begin", self._begin_clicked)
        self.pause = self._button("Pause", lambda: self._give(Command.PAUSE))
        self.next = self._button("Next", lambda: self._give(Command.NEXT))
        self.show_again = self._button("Show again", lambda: self._give(Command.SHOW_AGAIN))
        self.pain = self._button("I feel pain", lambda: self._give(Command.PAIN))
        self.stop = self._button("STOP (Esc)", lambda: self._give(Command.STOP))
        self.stop.setObjectName("stop")
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, lambda: self._give(Command.STOP))

        side = QVBoxLayout()
        for widget in (self.choice, self._state, self._exercise, self._reps, self._attempts,
                       self._set):
            side.addWidget(widget)
        side.addSpacing(16)
        side.addLayout(self._angles)
        side.addStretch()
        for button in (self.begin, self.pause, self.next, self.show_again, self.pain,
                       self.stop):
            side.addWidget(button)
        left = QVBoxLayout()
        left.addWidget(self._video, stretch=1)
        left.addWidget(self._message)
        layout = QHBoxLayout(self)
        layout.addLayout(left, stretch=3)
        layout.addLayout(side, stretch=1)
        self.show_progress(Progress(State.IDLE))

    def run_every(self, milliseconds: int, function) -> None:
        self._timer = QTimer(self, timerType=Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(function)
        self._timer.start(milliseconds)

    def show_observation(self, observation: Observation) -> None:
        near_only = any(name.startswith("near_") for name in self._shown_angles)
        image = draw(observation, self._mirror, self._level, near_only,
                     legs=any("knee" in name for name in self._shown_angles))
        height, width = image.shape[:2]
        picture = QImage(image.data, width, height, 3 * width, QImage.Format.Format_BGR888)
        self._video.setPixmap(QPixmap.fromImage(picture).scaled(
            self._video.size(), Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation))
        for name, label in self._angle_labels.items():
            angle = observation.angles.get(name)
            label.setText("hidden" if angle is None else f"{angle:.0f}°")

    def _show_angles(self, names: tuple[str, ...]) -> None:
        self._shown_angles = names
        self._angle_labels = {}
        while item := self._angles.takeAt(0):
            item.widget().deleteLater()
        for row, name in enumerate(sorted(names)):
            self._angles.addWidget(QLabel(name.replace("_", " ").capitalize()), row, 0)
            self._angle_labels[name] = QLabel()
            self._angles.addWidget(self._angle_labels[name], row, 1)

    def show_progress(self, p: Progress) -> None:
        self._level = p.level
        if p.angles != self._shown_angles:
            self._show_angles(p.angles)
        self.choice.setEnabled(p.state in (State.IDLE, State.SUMMARY))
        self._message.setText(p.message)
        self._message.setStyleSheet(
            f"font-size: 28px; font-weight: bold; color: {COLORS[p.level]};")
        self._state.setText(p.state.name.replace("_", " ").capitalize())
        self._exercise.setText(p.exercise)
        self._reps.setText(str(p.reps) if p.target_reps else "")
        self._attempts.setText(f"Correct: {p.reps} / {p.attempts} attempts\n"
                               f"Target: {p.target_reps} correct" if p.target_reps else "")
        self._set.setText(f"Set {p.set_number} of {p.sets}" if p.sets else "")
        # After a stop, going on takes a separate, deliberate click.
        self._begin_command = (Command.RESET if p.state is State.EMERGENCY_STOP
                               else Command.BEGIN)
        self.begin.setText({State.EMERGENCY_STOP: "Reset", State.PAUSED: "Continue"}
                           .get(p.state, "Begin"))
        self.begin.setEnabled(p.state in (State.IDLE, State.PAUSED, State.EMERGENCY_STOP,
                                          State.SUMMARY))
        self.pause.setEnabled(p.state in ACTIVE)
        self.next.setEnabled(p.state in ACTIVE)
        self.show_again.setEnabled(p.state in CAN_SHOW_AGAIN)
        self.pain.setEnabled(p.state in ACTIVE or p.state is State.PAUSED)

    def _button(self, text, clicked):
        button = QPushButton(text)
        button.clicked.connect(clicked)
        # Otherwise the space bar presses the last button again.
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return button

    def _begin_clicked(self):
        self._give(self._begin_command)

    def _give(self, command: Command):
        self._bus.publish(CommandGiven(command))
