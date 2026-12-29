"""NAO in CoppeliaSim."""

import math
from pathlib import Path

from nao_coach.core.types import EyeColor, JointLimits, RobotError
from nao_coach.robot.nao import REFERENCE_LIMITS
from nao_coach.robot.simulator import Simulator, SimulatorTimeout
from nao_coach.robot.threaded import ThreadedRobot

JOINTS = tuple(REFERENCE_LIMITS)

# Finds the joints once and keeps them in the global table `nao`.
SCENE_INFO = """
    nao = {}
    eyes = {}
    local info = {path = sim.scene.path, recorder = 'missing', joints = {},
                  realtime = sim.scene.simulation.realtime}
    for _, o in ipairs(sim.scene:getObjects({types = {'joint', 'dummy'}})) do
        if o.type == 'joint' then
            nao[o.name] = o
            info.joints[o.name] = {o.bounds[1], o.bounds[2]}
        elseif o.name == 'JointRecorder' then
            info.recorder = o.children[1].script.enabled and 'active' or 'disabled'
        end
    end
    for _, o in ipairs(sim.scene:getObjects({types = {'shape'}})) do
        for _, mesh in ipairs(o.meshes) do
            if mesh.colorName == 'NAO_EYES' or mesh.colorName == 'NAO_EYES_LIGHT' then
                eyes[#eyes + 1] = mesh
            end
        end
    end
    info.eyes = #eyes
    return info
"""


def check_scene(info: dict, expected: Path) -> None:
    """Raise a RobotError that says what is wrong with the scene and how to fix it."""
    opened = Path(info["path"]).name if info["path"] else "an unsaved scene"
    if opened != expected.name:
        raise RobotError(f"The wrong scene is open in CoppeliaSim: {opened}. Open {expected}.")
    if info["recorder"] == "active":
        raise RobotError(
            "JointRecorder is active and would override our commands. Rebuild the scene: "
            "python scripts/build_scene.py --force")
    missing = sorted(set(JOINTS) - set(info["joints"]))
    if missing:
        raise RobotError(f"NAO is missing from the scene, or lacks joints: {', '.join(missing)}")
    if not info["eyes"]:
        raise RobotError("NAO's eyes were not found in the scene.")
    if not info["realtime"]:
        raise RobotError("Real-time mode is off. Rebuild the scene: "
                         "python scripts/build_scene.py --force")


class CoppeliaRobot(ThreadedRobot):
    def __init__(self, scene: Path, call_timeout: float, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._scene = scene
        self._call_timeout = call_timeout
        self._simulator: Simulator | None = None
        self._started = False

    def _open(self):
        self._simulator = Simulator(self._call_timeout)
        info = self._simulator.run_lua(SCENE_INFO)
        check_scene(info, self._scene)
        self._simulator.start()
        self._started = True
        # The fingers are left alone: most of them share one name.
        return {joint: JointLimits(*(math.degrees(v) for v in info["joints"][joint]))
                for joint in JOINTS}

    def _exchange(self, targets):
        commands = " ".join(f"nao.{joint}.targetPosition = {math.radians(angle)!r}"
                            for joint, angle in targets.items())
        result = self._simulator.run_lua(
            commands + " local r = {time = sim.scene.simulation.time}"
            " for name, o in pairs(nao) do r[name] = o.joint.position end return r")
        return result["time"], {joint: math.degrees(result[joint])
                                for joint in JOINTS}

    def _show_eyes(self, color):
        r, g, b = color.value
        glow = 0 if color is EyeColor.NEUTRAL else 0.6
        self._simulator.run_lua(
            f"for _, mesh in ipairs(eyes) do mesh.color.diffuse = {{{r}, {g}, {b}}}"
            f" mesh.color.emission = {{{r * glow}, {g * glow}, {b * glow}}} end")

    def _close(self, failure):
        if not self._simulator:
            return
        try:
            # A blocked simulator would only make us wait again.
            if self._started and not isinstance(failure, SimulatorTimeout):
                self._show_eyes(EyeColor.NEUTRAL)
                self._simulator.stop()
        finally:
            self._simulator.close()
