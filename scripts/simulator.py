"""Connection to CoppeliaSim shared by the Stage 1 scripts."""

import time
from contextlib import contextmanager
from pathlib import Path

import sim
from sim.zmqremoteapi import ZMQRemoteAPI

SCENE = Path(__file__).resolve().parents[1] / "scenes" / "nao_coach.ttt"


@contextmanager
def connect(timeout=15):
    """Yield a connected `sim`; every call fails after `timeout` seconds."""
    client = None
    try:
        client = ZMQRemoteAPI()
        sim.Object._callMethod = lambda target, name, *args: client.callEx(
            target, name, args, timeout=timeout
        )
        yield sim
    except TimeoutError:
        raise SystemExit("CoppeliaSim did not answer; is it running, with no dialog open?")
    finally:
        if client:
            client.cleanup()


def run_lua(code):
    """Run Lua inside CoppeliaSim. One call takes about one simulation step
    (50 ms), so work on many joints is batched into a single call."""
    return sim.self.executeString(code)


def wait_for_state(stopped, timeout=10):
    simulation = sim.scene.simulation
    deadline = time.monotonic() + timeout
    while (simulation.state == sim.simulationState.stopped) != stopped:
        if time.monotonic() > deadline:
            raise SystemExit("the simulation did not change state in time")
        time.sleep(0.02)


@contextmanager
def running_simulation():
    """Run the simulation inside the block and always stop it afterwards."""
    if sim.scene.simulation.state != sim.simulationState.stopped:
        raise SystemExit("a simulation is already running; stop it first")
    sim.scene.simulation.start()
    try:
        wait_for_state(stopped=False)
        yield
    finally:
        sim.scene.simulation.stop()
        wait_for_state(stopped=True)


def require_nao_scene():
    if Path(sim.scene.path).name != SCENE.name:
        raise SystemExit(f"open {SCENE} in CoppeliaSim first")
