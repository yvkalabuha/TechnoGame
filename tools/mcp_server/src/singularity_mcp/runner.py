"""Running the existing platform scripts as subprocesses.

Subprocesses keep stray output of those scripts away from the stdio protocol channel and
let tests replace the whole outside world with a fake runner.
"""

from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# tools/mcp_server/src/singularity_mcp/runner.py -> repository root
REPO_ROOT = Path(__file__).resolve().parents[4]
TIMEOUT_S = 90


@dataclass(frozen=True)
class Run:
    code: int
    out: str
    err: str


Runner = Callable[[Sequence[str]], Run]


def subprocess_runner(root: Path = REPO_ROOT, timeout_s: float = TIMEOUT_S) -> Runner:
    def run(argv: Sequence[str]) -> Run:
        try:
            r = subprocess.run(
                [sys.executable, *argv], cwd=root, stdin=subprocess.DEVNULL,
                capture_output=True, text=True, timeout=timeout_s, check=False,
            )
        except subprocess.TimeoutExpired:
            return Run(124, "", f"timeout after {timeout_s:g} s")
        return Run(r.returncode, r.stdout, r.stderr)

    return run


def parse_json(run: Run, what: str) -> Any:
    """The JSON document of a script: its last stdout line that starts with [ or {."""
    if run.code != 0:
        # The full text goes out; the server masks it and only then cuts it to size.
        raise ToolFailure(f"{what} failed (exit {run.code}): {run.err.strip() or run.out.strip()}")
    # split("\n"), not splitlines(): U+2028 inside a JSON string must not split the line.
    for line in reversed(run.out.split("\n")):
        if line.startswith(("[", "{")):
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                break
    raise ToolFailure(f"{what}: no JSON in the output")


class ToolFailure(Exception):
    """An expected failure; its message is shown to the agent."""
