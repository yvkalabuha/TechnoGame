from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

import pytest

from singularity_mcp.runner import Run

REPO = Path(__file__).resolve().parents[3]


class FakeRunner:
    """Answers the platform scripts from a table keyed by the script and the table/flag."""

    def __init__(self, answers: dict[str, object] | None = None) -> None:
        self.answers = answers or {}
        self.calls: list[list[str]] = []

    def __call__(self, argv: Sequence[str]) -> Run:
        self.calls.append(list(argv))
        script = Path(argv[0]).name
        key = f"{script}:{argv[2]}" if script == "kb_db.py" else script
        if key not in self.answers:
            return Run(1, "", f"no fake answer for {key}")
        ans = self.answers[key]
        if callable(ans):
            ans = ans(list(argv))
        if isinstance(ans, Run):
            return ans
        return Run(0, "kb_db: built items=1\n" + json.dumps(ans) + "\n", "")


@pytest.fixture
def root(tmp_path: Path) -> Path:
    (tmp_path / "development" / "tasks").mkdir(parents=True)
    (tmp_path / "development" / "tasks" / "T.md").write_text("task body", encoding="utf-8")
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / "secret.md").write_text("hidden", encoding="utf-8")
    return tmp_path
