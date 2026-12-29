import pytest

from nao_coach.core.state_machine import ACTIVE, InvalidTransition, State, StateMachine

ORDER = [State.PROFILE, State.PLAN, State.POSITIONING, State.DEMO, State.EXERCISE,
         State.REST, State.SUMMARY]


def machine_in(state):
    machine = StateMachine()
    for step in ORDER[:ORDER.index(state) + 1]:
        machine.go_to(step)
    return machine


def test_a_full_session():
    changes = []
    machine = StateMachine(on_change=lambda old, new: changes.append(new))
    for state in ORDER + [State.IDLE]:
        machine.go_to(state)
    assert changes == ORDER + [State.IDLE]


def test_the_active_states():
    assert ACTIVE == set(ORDER)


@pytest.mark.parametrize("state", ORDER)
def test_pause_returns_to_the_same_state(state):
    machine = machine_in(state)
    machine.pause()
    assert machine.state is State.PAUSED
    machine.resume()
    assert machine.state is state


@pytest.mark.parametrize("state", ORDER)
@pytest.mark.parametrize("paused", [False, True])
def test_emergency_stop_from_every_active_state(state, paused):
    machine = machine_in(state)
    if paused:
        machine.pause()
    machine.emergency_stop()
    assert machine.state is State.EMERGENCY_STOP
    with pytest.raises(InvalidTransition):
        machine.resume()
    machine.reset()
    assert machine.state is State.IDLE


@pytest.mark.parametrize("next_state", [State.EXERCISE, State.POSITIONING, State.SUMMARY])
def test_after_a_rest(next_state):
    machine = machine_in(State.REST)
    machine.go_to(next_state)
    assert machine.state is next_state


def test_a_fall_can_stop_nao_without_a_session():
    machine = StateMachine()
    machine.emergency_stop(from_idle=True)
    assert machine.state is State.EMERGENCY_STOP


def test_steps_cannot_be_skipped():
    machine = StateMachine()
    for forbidden in (State.EXERCISE, State.PAUSED, State.EMERGENCY_STOP):
        with pytest.raises(InvalidTransition):
            machine.go_to(forbidden)
    assert machine.state is State.IDLE
    for action in (machine.pause, machine.resume, machine.emergency_stop, machine.reset):
        with pytest.raises(InvalidTransition):
            action()
