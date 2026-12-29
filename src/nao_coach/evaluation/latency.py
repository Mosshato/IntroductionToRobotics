"""Time from a frame's arrival to the decision made from it.

The delay inside the camera itself, before the frame arrives, is not included.
"""

import statistics


class LatencyLog:
    def __init__(self):
        self._values: list[float] = []

    def add(self, milliseconds: float) -> None:
        self._values.append(milliseconds)

    def summary(self) -> str:
        if len(self._values) < 2:
            return "latency: not enough frames"
        p95 = statistics.quantiles(self._values, n=20)[-1]
        return (f"latency from frame to decision over {len(self._values)} frames: "
                f"median {statistics.median(self._values):.0f} ms, p95 {p95:.0f} ms, "
                f"max {max(self._values):.0f} ms")
