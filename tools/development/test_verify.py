"""verify.py selects steps without resolving tools the selected steps do not need."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify  # noqa: E402


def no_dotnet() -> str:
    raise AssertionError("dotnet must not be resolved for this selection")


class StepSelection(unittest.TestCase):
    def test_only_mcp_server_does_not_need_dotnet(self) -> None:
        with mock.patch.object(verify, "dotnet", no_dotnet), mock.patch.object(verify, "uv", lambda: "/x/uv"):
            names = [n for n, _ in verify.steps(False, False, frozenset({"mcp_server"}))]
        self.assertIn("mcp_server", names)
        self.assertNotIn("build", names)

    def test_only_mcp_server_without_uv_is_a_failing_step(self) -> None:
        with mock.patch.object(verify, "dotnet", no_dotnet), mock.patch.object(verify, "uv", lambda: None):
            steps = dict(verify.steps(False, False, frozenset({"mcp_server"})))
        self.assertIn("SystemExit", " ".join(steps["mcp_server"]))

    def test_full_without_uv_skips(self) -> None:
        with mock.patch.object(verify, "dotnet", lambda: "dotnet"), mock.patch.object(verify, "uv", lambda: None):
            names = [n for n, _ in verify.steps(True, False)]
        self.assertNotIn("mcp_server", names)
        self.assertIn("build", names)


if __name__ == "__main__":
    unittest.main()
