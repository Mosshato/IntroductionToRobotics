"""Move both of NAO's arms and return them to the initial pose.

Usage: python scripts/move_arms.py
Prints the error between the commanded and the measured joint angles.
"""

import math

from simulator import connect, require_nao_scene, run_lua, running_simulation

ARM_JOINTS = [side + name for side in "LR"
              for name in ("ShoulderPitch", "ShoulderRoll", "ElbowYaw", "ElbowRoll")]
# Left arm angles in degrees. The right arm mirrors every joint except the pitch.
# With the arms down, ElbowYaw must be turned before bending the elbow: at 0 the
# forearm swings inwards and hits the body.
POSES = [
    ("arms out to the sides", {"ShoulderPitch": 0, "ShoulderRoll": 70, "ElbowRoll": -5}),
    ("arms down", {"ShoulderPitch": 80, "ShoulderRoll": 10, "ElbowYaw": -90,
                   "ElbowRoll": -5}),
    ("elbows bent", {"ShoulderPitch": 80, "ShoulderRoll": 10, "ElbowYaw": -90,
                     "ElbowRoll": -80}),
]
MOVE_SECONDS = 2.0
HOLD_SECONDS = 0.5

FIND_JOINTS = """
    arm = {}
    local result = {}
    for _, o in ipairs(sim.scene:getObjects({types = {'joint'}})) do
        for _, name in ipairs({%s}) do
            if o.name == name then
                arm[name] = o
                result[name] = {o.bounds[1], o.bounds[2], o.joint.position}
            end
        end
    end
    return result
""" % ", ".join(f"'{name}'" for name in ARM_JOINTS)


def exchange(targets):
    """Send all targets and read the time and all positions, in one call."""
    commands = "\n".join(f"arm.{n}.targetPosition = {v!r}" for n, v in targets.items())
    reads = ", ".join(f"{n} = arm.{n}.joint.position" for n in ARM_JOINTS)
    result = run_lua(f"{commands}\nreturn {{time = sim.scene.simulation.time, {reads}}}")
    return result["time"], {name: result[name] for name in ARM_JOINTS}


def full_pose(left_arm, initial):
    """Mirror a left arm pose to the right arm; other joints stay as they were."""
    pose = dict(initial)
    for name, degrees in left_arm.items():
        pose["L" + name] = math.radians(degrees)
        pose["R" + name] = math.radians(degrees if name.endswith("Pitch") else -degrees)
    return pose


def move(start, goal):
    """Move smoothly from start to goal, then hold. Return the largest tracking
    error on the way and the largest error at the end, in radians."""
    begin, _ = exchange(start)
    elapsed, worst = 0.0, 0.0
    while True:
        part = min(elapsed / MOVE_SECONDS, 1.0)
        blend = (1 - math.cos(math.pi * part)) / 2
        targets = {n: start[n] + (goal[n] - start[n]) * blend for n in ARM_JOINTS}
        now, positions = exchange(targets)
        elapsed = now - begin
        error = max(abs(positions[n] - targets[n]) for n in ARM_JOINTS)
        worst = max(worst, error)
        if elapsed >= MOVE_SECONDS + HOLD_SECONDS:
            return worst, error


def main():
    with connect():
        require_nao_scene()
        joints = run_lua(FIND_JOINTS)
        missing = set(ARM_JOINTS) - set(joints)
        if missing:
            raise SystemExit(f"joints not found: {sorted(missing)}")
        initial = {name: joints[name][2] for name in ARM_JOINTS}
        steps = [(name, full_pose(pose, initial)) for name, pose in POSES]
        steps.append(("initial pose", initial))
        for step, pose in steps:
            for name, angle in pose.items():
                low, high, _ = joints[name]
                if not low - 1e-6 <= angle <= high + 1e-6:
                    raise SystemExit(f"{step}: {name} is outside its limits")

        with running_simulation():
            current = initial
            for step, pose in steps:
                worst, final = move(current, pose)
                print(f"{step:<22} largest error while moving "
                      f"{math.degrees(worst):.2f} deg, at the end {math.degrees(final):.2f} deg")
                current = pose


if __name__ == "__main__":
    main()
