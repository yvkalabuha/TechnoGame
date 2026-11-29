"""Test launcher: the real stdio server with a fake runner, so a call over the wire needs no outside world."""

from pathlib import Path

from conftest import REPO, FakeRunner
from singularity_mcp.server import build_server

if __name__ == "__main__":
    fake = FakeRunner({"capacity.py": {
        "cores": 4, "load1": 1.5, "heavy": {"test": 0, "godot": 0, "land": 0}, "test_runs": 0,
        "agent_slots_free": 2, "autopilot_stopped": False, "block_tests": False, "locks": {}}})
    build_server(fake, Path(REPO)).run("stdio")
