import importlib.util
import json
import os
import subprocess
from pathlib import Path

from scenarios.scenarios import SCENARIOS

ROOT = Path(__file__).resolve().parent.parent
TRY = ROOT / "scripts" / "try.sh"


def _make_bodies():
    spec = importlib.util.spec_from_file_location("make_bodies", ROOT / "scripts" / "make_bodies.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_body_files_match_scenarios():
    make = _make_bodies()
    files = sorted((ROOT / "scenarios" / "body").glob("*.json"))
    assert [f.name for f in files] == [f"{i:02d}.json" for i in range(1, 7)]
    for f, s in zip(files, SCENARIOS):
        text = f.read_text(encoding="utf-8")
        assert text == make.body(s["input"]) and text.count("\n") == 1
        assert json.loads(text) == {"input_value": s["input"], "input_type": "chat", "output_type": "chat"}


def test_try_script_syntax_and_usage_without_key():
    assert subprocess.run(["bash", "-n", str(TRY)]).returncode == 0
    assert os.access(TRY, os.X_OK)
    env = {k: v for k, v in os.environ.items() if k != "KEY"}
    out = subprocess.run([str(TRY), "1"], env=env, capture_output=True, text=True)
    assert out.returncode == 2 and out.stdout.startswith("사용: ")
