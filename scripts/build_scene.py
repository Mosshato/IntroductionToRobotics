"""Build scenes/nao_coach.ttt from CoppeliaSim's default scene and NAO.ttm.

Usage: python scripts/build_scene.py [--force]
The new scene opens in its own tab. The official model file is not changed.
"""

import argparse
from pathlib import Path

from simulator import SCENE, connect, run_lua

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
    if SCENE.exists() and not args.force:
        raise SystemExit(f"{SCENE} already exists; use --force to overwrite it")

    with connect() as sim:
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
        SCENE.parent.mkdir(exist_ok=True)
        sim.scene.save(str(SCENE))
        # Reopen the file: this checks it and gives the open scene its path.
        sim.app.loadScene(str(SCENE))
        if run_lua(RECORDER % "") is not False:
            raise SystemExit("JointRecorder is enabled again in the saved scene")
    print(f"saved {SCENE}")


if __name__ == "__main__":
    main()
