"""The main design rule: a new exercise is one new file and nothing else."""

import hashlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def fingerprints(folder):
    return {p.relative_to(folder): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*.py")}


def list_exercises(source):
    run = subprocess.run(
        [sys.executable, "-m", "nao_coach", "--list-exercises"], cwd=source,
        env=os.environ | {"PYTHONPATH": str(source), "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stderr
    return run.stdout


def test_one_new_file_is_enough(tmp_path):
    source = tmp_path / "src"
    shutil.copytree(ROOT / "src" / "nao_coach", source / "nao_coach",
                    ignore=shutil.ignore_patterns("__pycache__"))
    before = fingerprints(source)
    assert "example_raise" not in list_exercises(source)

    guide = (ROOT / "docs" / "adding_an_exercise.md").read_text(encoding="utf-8")
    example = re.search(r"```python\n(.*?)```", guide, re.DOTALL).group(1)
    new_file = Path("nao_coach/exercises/example_raise.py")
    (source / new_file).write_text(example, encoding="utf-8")

    assert "example_raise: Example raise (front view)" in list_exercises(source)
    after = fingerprints(source)
    assert set(after) - set(before) == {new_file}
    assert all(after[path] == digest for path, digest in before.items())
