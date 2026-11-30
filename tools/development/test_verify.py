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


class SandboxedTestStep(unittest.TestCase):
    def test_only_the_test_step_is_sandboxed(self) -> None:
        sb = mock.Mock()
        sb.run.return_value = (0, "ok")
        with mock.patch.object(verify, "make_sandbox", return_value=sb) as mk:
            self.assertEqual(verify.execute("test", ["dn", "test"], {}, True), (0, "ok"))
            mk.assert_called_once_with("dn")
            rc, out = verify.execute("registry", [sys.executable, "-c", "print('x')"], {}, True)
        self.assertEqual((rc, out.strip()), (0, "x"))
        self.assertEqual(sb.run.call_count, 1)

    def test_without_the_flag_the_step_runs_directly(self) -> None:
        with mock.patch.object(verify, "make_sandbox", side_effect=AssertionError("no sandbox")):
            rc, _ = verify.execute("test", [sys.executable, "-c", "pass"], {}, False)
        self.assertEqual(rc, 0)

    def test_missing_sandbox_fails_instead_of_running_unsandboxed(self) -> None:
        with mock.patch.object(verify, "make_sandbox", side_effect=RuntimeError("no bwrap")):
            rc, out = verify.execute("test", [sys.executable, "-c", "print('ran')"], {}, True)
        self.assertEqual(rc, 1)
        self.assertNotIn("ran", out)


class SandboxFromMain(unittest.TestCase):
    def test_sandbox_module_comes_from_the_exported_root(self) -> None:
        import os
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            pkg = Path(d) / "tools" / "llm_worker"
            pkg.mkdir(parents=True)
            (pkg / "__init__.py").write_text("")
            (pkg / "sandbox.py").write_text("class Sandbox:\n    def __init__(self, workdir, extra_ro=()):\n        self.who = 'exported'\n    def self_test(self):\n        pass\n")
            saved = {k: v for k, v in sys.modules.items() if k == "tools" or k.startswith("tools.")}
            for k in saved:
                del sys.modules[k]
            try:
                with mock.patch.dict(os.environ, {"SINGULARITY_SANDBOX_ROOT": d}):
                    self.assertEqual(verify.make_sandbox(sys.executable).who, "exported")
            finally:
                for k in [k for k in sys.modules if k == "tools" or k.startswith("tools.")]:
                    del sys.modules[k]
                sys.modules.update(saved)


def _bwrap_works() -> bool:
    try:
        verify.make_sandbox(sys.executable)
        return True
    except Exception:
        return False


@unittest.skipUnless(_bwrap_works(), "bwrap with user namespaces is not available")
class SandboxIsolation(unittest.TestCase):
    """Probes from inside the sandbox that the test step gets: no network, no $HOME, read-only caches."""

    def setUp(self) -> None:
        self.sb = verify.make_sandbox("/usr/bin/python3")

    def test_network_is_unreachable(self) -> None:
        import socket
        import threading
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        self.addCleanup(srv.close)
        accepted = []
        threading.Thread(target=lambda: accepted.append(srv.accept()), daemon=True).start()
        probe = f"import socket; socket.create_connection(('127.0.0.1', {srv.getsockname()[1]}), timeout=3)"
        rc, out = self.sb.run(["/usr/bin/python3", "-c", probe], timeout=30)
        self.assertNotEqual(rc, 0, out)
        self.assertEqual(accepted, [])

    def test_home_is_empty_except_toolchain_dirs(self) -> None:
        rc, out = self.sb.run(["/bin/ls", "-A", str(Path.home())], timeout=30)
        self.assertEqual(rc, 0, out)
        home = Path.home()
        # the bound worktree leaves its leading directory under $HOME when the repository lives there
        shown = {verify.ROOT.relative_to(home).parts[0]} if verify.ROOT.is_relative_to(home) else set()
        self.assertLessEqual(set(out.split()), {".dotnet", ".nuget"} | shown)

    def test_package_cache_is_read_only(self) -> None:
        pk = Path.home() / ".nuget" / "packages"
        if not pk.is_dir():
            self.skipTest("no NuGet package folder")
        rc, _ = self.sb.run(["/bin/touch", str(pk / ".sandbox-probe")], timeout=30)
        self.assertNotEqual(rc, 0)
        self.assertFalse((pk / ".sandbox-probe").exists())


if __name__ == "__main__":
    unittest.main()
