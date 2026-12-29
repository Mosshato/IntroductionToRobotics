"""The session states and the moves allowed between them."""

from collections.abc import Callable
from enum import Enum, auto


class State(Enum):
    IDLE = auto()
    PROFILE = auto()
    PLAN = auto()
    POSITIONING = auto()
    DEMO = auto()
    EXERCISE = auto()
    REST = auto()
    SUMMARY = auto()
    PAUSED = auto()
    EMERGENCY_STOP = auto()


ALLOWED = {
    State.IDLE: {State.PROFILE},
    State.PROFILE: {State.PLAN},
    State.PLAN: {State.POSITIONING},
    State.POSITIONING: {State.DEMO},
    State.DEMO: {State.EXERCISE},
    State.EXERCISE: {State.REST, State.DEMO},  # DEMO: show it again
    # Another set, the next exercise, or the end.
    State.REST: {State.EXERCISE, State.DEMO, State.POSITIONING, State.SUMMARY},
    State.SUMMARY: {State.IDLE},
}
ACTIVE = set(ALLOWED) - {State.IDLE}


class InvalidTransition(ValueError):
    pass


class StateMachine:
    def __init__(self, on_change: Callable[[State, State], None] = lambda old, new: None):
        self.state = State.IDLE
        self._paused_from: State | None = None
        self._on_change = on_change

    def go_to(self, new: State) -> None:
        if new not in ALLOWED.get(self.state, ()):
            raise InvalidTransition(f"{self.state.name} -> {new.name} is not allowed")
        self._set(new)

    def pause(self) -> None:
        if self.state not in ACTIVE:
            raise InvalidTransition(f"cannot pause in {self.state.name}")
        self._paused_from = self.state
        self._set(State.PAUSED)

    def resume(self) -> None:
        if self.state is not State.PAUSED:
            raise InvalidTransition(f"cannot resume in {self.state.name}")
        self._set(self._paused_from)

    def emergency_stop(self, from_idle: bool = False) -> None:
        """`from_idle`: also stop when no session is running, e.g. after a fall."""
        if self.state not in ACTIVE | {State.PAUSED} and not (
                from_idle and self.state is State.IDLE):
            raise InvalidTransition(f"nothing to stop in {self.state.name}")
        self._set(State.EMERGENCY_STOP)

    def reset(self) -> None:
        if self.state is not State.EMERGENCY_STOP:
            raise InvalidTransition(f"cannot reset in {self.state.name}")
        self._set(State.IDLE)

    def _set(self, new: State) -> None:
        old, self.state = self.state, new
        self._on_change(old, new)
