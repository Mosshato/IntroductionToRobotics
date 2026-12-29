"""Connection to CoppeliaSim. Every call has a timeout.

Use it from one thread only. The `sim` library is imported when connecting, so
the rest of the program works without it.
"""

import time

from nao_coach.core.types import RobotError


class SimulatorTimeout(RobotError):
    pass


class Simulator:
    def __init__(self, timeout: float):
        import sim
        from sim.zmqremoteapi import ZMQRemoteAPI

        self._timeout = timeout
        self._client = None
        try:
            self._client = ZMQRemoteAPI()  # has its own 5 s timeout
        except TimeoutError:
            raise SimulatorTimeout(
                "CoppeliaSim did not answer. Open it, and close any dialog in it "
                "(such as Registration)."
            ) from None
        sim.Object._callMethod = self._call
        self.sim = sim

    def _call(self, target, name, *args):
        from sim.zmqremoteapi import RemoteGoneError

        try:
            return self._client.callEx(target, name, args, timeout=self._timeout)
        except (TimeoutError, RemoteGoneError):
            raise SimulatorTimeout(
                f"CoppeliaSim stopped answering for {self._timeout:g} s. Close any "
                "dialog in it (such as Registration), then start the coach again."
            ) from None

    def run_lua(self, code: str):
        """Run Lua inside CoppeliaSim. One call takes about one simulation step
        (50 ms), so work on many joints is batched into a single call."""
        # Not sim.self: that object remembers the script of an older connection.
        return self._call(self.sim.handle_self, "executeString", code)

    def is_stopped(self) -> bool:
        return self.run_lua("return sim.scene.simulation.state"
                            " == sim.simulationState.stopped")

    def start(self) -> None:
        if not self.is_stopped():
            raise RobotError("A simulation is already running in CoppeliaSim. Stop it first.")
        self.sim.scene.simulation.start()
        self._wait_until_stopped_is(False)

    def stop(self) -> None:
        self.sim.scene.simulation.stop()
        self._wait_until_stopped_is(True)

    def _wait_until_stopped_is(self, stopped):
        deadline = time.monotonic() + 10
        while self.is_stopped() != stopped:
            if time.monotonic() > deadline:
                raise RobotError("The simulation did not start or stop in time.")
            time.sleep(0.02)

    def close(self) -> None:
        self._client.cleanup()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
