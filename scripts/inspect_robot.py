"""List NAO's joints, limits and sensors, and read each sensor once.

Usage: python scripts/inspect_robot.py
"""

import math
import time

import numpy as np

from nao_coach.core.types import RobotError
from nao_coach.robot.simulator import Simulator

LIST_OBJECTS = """
    local result = {}
    for _, kind in ipairs({'joint', 'visionSensor', 'forceSensor', 'proximitySensor'}) do
        for _, o in ipairs(sim.scene:getObjects({types = {kind}})) do
            local row = {kind = kind, name = o.name, parent = o.parent.name, handle = o.handle}
            if kind == 'joint' then
                row.bounds = {o.bounds[1], o.bounds[2]}
                row.position = o.joint.position
            elseif kind == 'visionSensor' then
                row.height = o.worldPosition[3]
            end
            result[#result + 1] = row
        end
    end
    return result
"""


def main():
    with Simulator(timeout=15) as simulator:
        sim, run_lua = simulator.sim, simulator.run_lua
        objects = run_lua(LIST_OBJECTS)
        joints = [o for o in objects if o["kind"] == "joint"]
        # The finger joints below the first knuckle are all called "joint".
        body = [o for o in joints if o["name"] != "joint" and "Finger" not in o["name"]
                and "Thumb" not in o["name"]]
        print(f"{len(joints)} joints ({len(joints) - len(body)} of them in the fingers)")
        for o in body:
            low, high = (math.degrees(v) for v in o["bounds"])
            print(f"  {o['name']:<15} {low:7.1f} to {high:6.1f} deg, "
                  f"now {math.degrees(o['position']):5.1f}")

        simulator.start()
        try:
            time.sleep(2)  # let the robot settle on its feet
            forces = run_lua("""
                local result = {}
                for _, o in ipairs(sim.scene:getObjects({types = {'forceSensor'}})) do
                    if o.name:find('Fsr') then  -- the accelerometer has one inside
                        local f = o.dynamics.force
                        result[#result + 1] = {name = o.name, z = f[3]}
                    end
                end
                return result
            """)
            print(f"{len(forces)} foot force sensors, total {sum(f['z'] for f in forces):.1f} N")
            for f in forces:
                print(f"  {f['name']}: {f['z']:.2f} N")
            torso = run_lua("""
                local result = {}
                for _, o in ipairs(sim.scene:getObjects({types = {'shape'}})) do
                    if o.name == 'GyroSensor' or o.name == 'Accelerometer' then
                        result[o.name] = o.customData.reading
                    end
                end
                return result
            """)
            for name, unit in (("GyroSensor", "rad/s"), ("Accelerometer", "m/s2")):
                values = ", ".join(f"{v:.2f}" for v in torso[name])
                print(f"{name} (x forward, y left, z up): {values} {unit}")

            cameras = [o for o in objects if o["kind"] == "visionSensor"]
            print(f"{len(cameras)} cameras")
            for o in cameras:
                camera = sim.Object(o["handle"])
                camera.handleSensor()  # these cameras only update on request
                image, resolution = camera.getImage()
                pixels = np.frombuffer(bytes(image), dtype=np.uint8)
                print(f"  {o['name']} at height {o['height']:.3f} m: {list(resolution)}, "
                      f"{pixels.size} bytes, contrast {pixels.std():.1f}")
        finally:
            simulator.stop()
        print(f"{sum(o['kind'] == 'proximitySensor' for o in objects)} proximity sensors")


if __name__ == "__main__":
    try:
        main()
    except RobotError as error:
        raise SystemExit(error)
