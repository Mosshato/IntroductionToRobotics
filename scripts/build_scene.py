"""Build scenes/nao_coach.ttt from CoppeliaSim's default scene and NAO.ttm.

Usage: python scripts/build_scene.py [--force]
The new scene opens in its own tab. The official model file is not changed.
"""

import argparse
from pathlib import Path

from nao_coach.config import ROOT, load_config
from nao_coach.core.types import RobotError
from nao_coach.robot.simulator import Simulator

RECORDER = """
    for _, o in ipairs(sim.scene:getObjects({types = {'dummy'}})) do
        if o.name == 'JointRecorder' then
            local recorder = o.children[1].script
            %s
            return recorder.enabled
        end
    end
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--force", action="store_true", help="overwrite the saved scene")
    args = parser.parse_args()
    scene = ROOT / load_config().robot.scene
    if scene.exists() and not args.force:
        raise SystemExit(f"{scene} already exists; use --force to overwrite it")

    with Simulator(timeout=15) as simulator:
        sim, run_lua = simulator.sim, simulator.run_lua
        sim.app.loadScene("", {"createNew": True})
        if sim.scene.path or sim.scene.getObjects({"types": ["joint"]}):
            raise SystemExit("the new scene is not empty; nothing was saved")
        model = Path(sim.app.paths.models) / "robots" / "mobile" / "NAO.ttm"
        sim.scene.loadModel(str(model))
        # JointRecorder replays a demo and sets every joint on every step, which
        # overrides our commands. The other NAO script only sets colours.
        if run_lua(RECORDER % "recorder.enabled = false") is not False:
            raise SystemExit("could not disable JointRecorder; nothing was saved")
        sim.scene.simulation.realtime = True
        scene.parent.mkdir(exist_ok=True)
        sim.scene.save(str(scene))
        # Reopen the file: this checks it and gives the open scene its path.
        sim.app.loadScene(str(scene))
        if run_lua(RECORDER % "") is not False:
            raise SystemExit("JointRecorder is enabled again in the saved scene")
    print(f"saved {scene}")


if __name__ == "__main__":
    try:
        main()
    except RobotError as error:
        raise SystemExit(error)
