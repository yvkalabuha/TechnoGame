"""verify.py selects steps without resolving tools the selected steps do not need."""
import contextlib
import io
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
    def test_dotnet_steps_are_sandboxed_and_only_the_restores_have_network(self) -> None:
        for name in ("restore", "restore_map", "build", "test", "selftest"):
            sb = mock.Mock()
            sb.run.return_value = (0, "ok")
            with mock.patch.object(verify, "make_sandbox", return_value=sb) as mk:
                self.assertEqual(verify.execute(name, ["/x/dotnet", name], {}, True), (0, "ok"))
            mk.assert_called_once_with("/x/dotnet")
            self.assertEqual(sb.run.call_args.kwargs["network"], name in ("restore", "restore_map"), name)

    def test_python_steps_are_sandboxed_without_network(self) -> None:  # DEBT-0148
        sb = mock.Mock()
        sb.run.return_value = (0, "ok")
        with mock.patch.object(verify, "make_sandbox", return_value=sb):
            self.assertEqual(verify.execute("registry", [sys.executable, "-c", "print('x')"], {}, True), (0, "ok"))
        sb.run.assert_called_once()
        self.assertFalse(sb.run.call_args.kwargs["network"])

    def test_every_step_of_the_plan_is_sandboxed_or_named_with_a_reason(self) -> None:  # DEBT-0148
        with mock.patch.object(verify, "dotnet", lambda: "/x/dotnet"), mock.patch.object(verify, "uv", lambda: "/x/uv"):
            names = [n for n, _ in verify.steps(True, True, sandbox=True, with_db=True)]
        self.assertIn("mcp_server", names)
        for name in names:
            sb = mock.Mock()
            sb.run.return_value = (0, "ok")
            with mock.patch.object(verify, "make_sandbox", return_value=sb):
                if name in verify.UNSANDBOXED:
                    self.assertTrue(verify.UNSANDBOXED[name], f"{name} stays outside without a reason")
                    continue
                verify.execute(name, ["/x/dotnet", name], {}, True)
            sb.run.assert_called_once()
        self.assertFalse(set(verify.UNSANDBOXED) - set(names), "a name in UNSANDBOXED that no step has")

    def test_a_step_named_unsandboxed_runs_directly(self) -> None:
        sb = mock.Mock()
        with mock.patch.object(verify, "make_sandbox", return_value=sb), \
             mock.patch.dict(verify.UNSANDBOXED, {"probe": "test"}):
            rc, out = verify.execute("probe", [sys.executable, "-c", "print('x')"], {}, True)
        self.assertEqual((rc, out.strip()), (0, "x"))
        sb.run.assert_not_called()

    def test_platform_step_runs_the_discovery_of_ci_once_instead_of_its_parts(self) -> None:  # DEBT-0149
        with mock.patch.object(verify, "dotnet", lambda: "dn"):
            plan = dict(verify.steps(False, False))
        self.assertEqual(plan["platform"][1:], ["-m", "unittest", "discover", "-s", "tools/development", "-p", "test_*.py"])
        for name in ("hooks", "errors", "kb_db", "land_guards", "verify_unit", "kb_structure"):
            self.assertNotIn(name, plan)

    def test_the_map_projects_are_restored_with_network_before_geo_builds_them(self) -> None:
        with mock.patch.object(verify, "dotnet", lambda: "dn"):
            names = [n for n, _ in verify.steps(False, False, sandbox=True)]
            plain = [n for n, _ in verify.steps(False, False)]
            only_map = [n for n, _ in verify.steps(False, True, frozenset({"map-tests"}), sandbox=True)]
        self.assertLess(names.index("restore_map"), names.index("geo"))
        self.assertNotIn("restore_map", plain)
        self.assertEqual(only_map[0], "restore_map")

    def test_the_pointer_to_the_sandbox_of_main_is_not_given_to_the_steps(self) -> None:  # DEBT-0143 #3
        import os
        seen: list[dict] = []
        with mock.patch.object(verify, "dotnet", lambda: "dn"), \
             mock.patch.object(verify, "execute", lambda name, cmd, env, sb: seen.append(env) or (0, "")), \
             mock.patch.dict(os.environ, {"SINGULARITY_SANDBOX_ROOT": "/main-copy"}), \
             mock.patch.object(sys, "argv", ["verify.py", "--only", "registry"]):
            self.assertEqual(verify.main(), 0)
            self.assertEqual(os.environ["SINGULARITY_SANDBOX_ROOT"], "/main-copy")  # make_sandbox still reads it
        self.assertEqual(len(seen), 1)
        self.assertNotIn("SINGULARITY_SANDBOX_ROOT", seen[0])

    def test_plan_has_a_restore_step_before_a_no_restore_build_only_when_sandboxed(self) -> None:
        with mock.patch.object(verify, "dotnet", lambda: "dn"):
            plain = dict(verify.steps(False, False))
            boxed = verify.steps(False, False, sandbox=True)
        self.assertNotIn("restore", plain)
        self.assertNotIn("--no-restore", plain["build"])
        names = [n for n, _ in boxed]
        self.assertLess(names.index("restore"), names.index("build"))
        self.assertIn("--no-restore", dict(boxed)["build"])

    def test_only_build_with_the_sandbox_flag_also_restores(self) -> None:
        ran: list[str] = []
        with mock.patch.object(verify, "dotnet", lambda: "dn"), \
             mock.patch.object(verify, "execute", lambda name, *a: ran.append(name) or (0, "")), \
             mock.patch.object(sys, "argv", ["verify.py", "--only", "build", "--sandbox-test"]):
            self.assertEqual(verify.main(), 0)
        self.assertEqual(ran, ["restore", "build"])

    def test_a_failing_bench_step_does_not_fail_verify_and_has_its_own_timeout(self) -> None:  # #653
        out = io.StringIO()
        calls = []

        def fake(name, cmd, env, sb):
            calls.append(name)
            return (1, "  6 monthly system(s): empty days 2,5 ms\nAssert failed") if name == "bench" else (0, "")
        with mock.patch.object(verify, "dotnet", lambda: "dn"), mock.patch.object(verify, "execute", fake), \
             mock.patch.object(sys, "argv", ["verify.py", "--only", "bench"]), contextlib.redirect_stdout(out):
            rc = verify.run()
        self.assertEqual((rc, calls), (0, ["bench"]))
        self.assertIn("bench tick_us=2500.0", out.getvalue())
        self.assertIn("verify: OK", out.getvalue())
        sb = mock.Mock()
        sb.run.return_value = (0, "")
        with mock.patch.object(verify, "make_sandbox", return_value=sb):
            verify.execute("bench", ["dn"], {}, True)
            verify.execute("test", ["dn"], {}, True)
        self.assertEqual([c.kwargs["timeout"] for c in sb.run.call_args_list], [300, 3600])

    def test_a_failed_restore_stops_the_run(self) -> None:
        ran: list[str] = []
        with mock.patch.object(verify, "dotnet", lambda: "dn"), \
             mock.patch.object(verify, "execute", lambda name, *a: ran.append(name) or (1 if name == "restore" else 0, "")), \
             mock.patch.object(sys, "argv", ["verify.py", "--only", "restore,build,test", "--sandbox-test"]):
            self.assertEqual(verify.main(), 1)
        self.assertEqual(ran, ["restore"])

    def test_without_the_flag_the_step_runs_directly(self) -> None:
        with mock.patch.object(verify, "make_sandbox", side_effect=AssertionError("no sandbox")):
            rc, _ = verify.execute("test", [sys.executable, "-c", "pass"], {}, False)
        self.assertEqual(rc, 0)

    def test_missing_sandbox_fails_instead_of_running_unsandboxed(self) -> None:
        with mock.patch.object(verify, "make_sandbox", side_effect=RuntimeError("no bwrap")):
            rc, out = verify.execute("test", [sys.executable, "-c", "print('ran')"], {}, True)
        self.assertEqual(rc, 1)
        self.assertNotIn("ran", out)


class DbStep(unittest.TestCase):  # TASK-0241, #639
    def names(self, **kw) -> list[str]:
        with mock.patch.object(verify, "dotnet", lambda: "dn"):
            return [n for n, _ in verify.steps(False, False, **kw)]

    def test_the_default_plan_has_no_db_step(self) -> None:
        self.assertNotIn("db", self.names())
        self.assertNotIn("db", self.names(sandbox=True))

    def test_the_flag_or_the_name_adds_it(self) -> None:
        self.assertIn("db", self.names(with_db=True))
        self.assertIn("db", self.names(only=frozenset({"db"})))

    def test_it_runs_outside_the_sandbox(self) -> None:
        self.assertIn("db", verify.UNSANDBOXED)

    def run_main(self, probe, argv) -> tuple[int, list[str], str]:
        import io
        from contextlib import redirect_stdout
        ran: list[str] = []
        buf = io.StringIO()
        with mock.patch.object(verify, "execute", lambda name, *a: ran.append(name) or (0, "")), \
             mock.patch.object(verify, "db_probe", probe), mock.patch.object(sys, "argv", ["verify.py", *argv]), \
             redirect_stdout(buf):
            rc = verify.main()
        return rc, ran, buf.getvalue()

    def test_no_server_is_a_visible_skip_not_a_failure(self) -> None:
        with mock.patch.object(verify, "db_host_answers", lambda env: False):
            rc, ran, out = self.run_main(lambda env: (verify.DB_SKIP_RC, ""), ["--only", "db"])
        self.assertEqual((rc, ran), (0, []))
        self.assertIn("db: skipped, no server", out)

    def test_host_server_answers_but_kb_db_says_no_is_a_failure(self) -> None:
        with mock.patch.object(verify, "db_host_answers", lambda env: True):
            rc, ran, out = self.run_main(lambda env: (verify.DB_SKIP_RC, ""), ["--only", "db"])
        self.assertEqual((rc, ran), (1, []))
        self.assertIn("kb_db.available() says no", out)

    def test_a_broken_probe_fails_the_step(self) -> None:
        rc, ran, out = self.run_main(lambda env: (1, "ImportError"), ["--only", "db"])
        self.assertEqual((rc, ran), (1, []))
        self.assertIn("ImportError", out)

    def test_with_a_server_the_tests_run(self) -> None:
        rc, ran, _ = self.run_main(lambda env: (0, ""), ["--only", "db"])
        self.assertEqual((rc, ran), (0, ["db"]))

    def test_the_environment_of_the_step_keeps_no_secrets(self) -> None:
        env = verify.db_env({"PATH": "/bin", "ANTHROPIC_API_KEY": "x", "GITHUB_TOKEN": "y", "SINGULARITY_KB_DB": "kb", "PGHOST": "/s"})
        self.assertEqual(set(env) - {"DOTNET_CLI_UI_LANGUAGE"}, {"PATH", "SINGULARITY_KB_DB", "PGHOST"})

    def test_the_test_modules_are_the_ones_that_skip_without_a_server(self) -> None:
        for name in verify.DB_TESTS:
            text = (Path(__file__).parent / f"{name}.py").read_text(encoding="utf-8")
            self.assertIn("kb_db.available()", text, name)


class OnlyNames(unittest.TestCase):
    def test_an_unknown_step_name_is_an_error(self) -> None:
        ran: list[str] = []
        with mock.patch.object(verify, "execute", lambda name, *a: ran.append(name) or (0, "")), \
             mock.patch.object(sys, "argv", ["verify.py", "--only", "registry,hooks"]):
            self.assertEqual(verify.main(), 2)
        self.assertEqual(ran, [])

    def test_the_known_names_are_the_steps_of_the_widest_plan(self) -> None:
        with mock.patch.object(verify, "dotnet", lambda: "dn"), mock.patch.object(verify, "uv", lambda: "/x/uv"):
            self.assertEqual({n for n, _ in verify.steps(True, True, sandbox=True, with_db=True)}, set(verify.KNOWN_STEPS))


class SandboxFromMain(unittest.TestCase):
    def test_sandbox_module_comes_from_the_exported_root(self) -> None:
        import os
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            pkg = Path(d) / "tools" / "llm_worker"
            pkg.mkdir(parents=True)
            (pkg / "__init__.py").write_text("")
            (pkg / "sandbox.py").write_text("class Sandbox:\n    def __init__(self, workdir, extra_ro=()):\n        self.who = 'exported'\n        self.env = {}\n    def self_test(self):\n        pass\n")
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
        self.assertLessEqual(set(out.split()), {".dotnet", ".nuget", ".cache", ".local"} | shown)  # caches, read-only

    def test_package_cache_is_read_only(self) -> None:
        pk = Path.home() / ".nuget" / "packages"
        if not pk.is_dir():
            self.skipTest("no NuGet package folder")
        rc, _ = self.sb.run(["/bin/touch", str(pk / ".sandbox-probe")], timeout=30)
        self.assertNotEqual(rc, 0)
        self.assertFalse((pk / ".sandbox-probe").exists())

    def test_host_cache_stays_read_only_during_restore(self) -> None:
        # restore has network and runs the targets of the branch's packages: it must not write the shared cache
        pk = Path.home() / ".nuget" / "packages"
        if not pk.is_dir():
            self.skipTest("no NuGet package folder")
        fresh = verify.package_folder()
        self.addCleanup(verify.discard_package_folder)
        rc, out = self.sb.run(["/bin/touch", str(pk / ".sandbox-probe")], timeout=30, network=True)
        self.assertNotEqual(rc, 0, out)
        self.assertFalse((pk / ".sandbox-probe").exists())
        rc, out = self.sb.run(["/bin/touch", str(fresh / "probe")], timeout=30, network=True)
        self.assertEqual(rc, 0, out)  # new packages go to the per-run folder
        rc, _ = self.sb.run(["/bin/touch", str(fresh / "probe2")], timeout=30)  # build, test, selftest: read-only
        self.assertNotEqual(rc, 0)
        self.assertEqual(self.sb.env["NUGET_PACKAGES"], str(fresh))
        self.assertEqual(self.sb.env["NUGET_FALLBACK_PACKAGES"], str(pk))

    def test_python_runs_inside_and_the_map_cache_is_read_only(self) -> None:  # DEBT-0148
        cache = verify.SHARED_MAP_CACHE
        if not cache.is_dir():
            self.skipTest("no map cache")
        rc, out = self.sb.run([sys.executable, "-c", "import os; print(os.environ['SINGULARITY_MAP_CACHE'])"], timeout=60)
        self.assertEqual((rc, out.strip()), (0, str(cache)))
        rc, _ = self.sb.run(["/bin/touch", str(cache / ".sandbox-probe")], timeout=30)
        self.assertNotEqual(rc, 0)
        self.assertFalse((cache / ".sandbox-probe").exists())

    def test_git_works_inside_and_the_git_directories_are_read_only(self) -> None:  # DEBT-0148
        rc, out = self.sb.run(["git", "rev-parse", "--git-dir"], timeout=60)
        self.assertEqual(rc, 0, out)
        for d in verify.git_dirs():
            rc, _ = self.sb.run(["/bin/touch", str(d / ".sandbox-probe")], timeout=30)
            self.assertNotEqual(rc, 0, d)
            self.assertFalse((d / ".sandbox-probe").exists())

    def test_the_networked_steps_get_no_host_mounts_of_the_offline_ones(self) -> None:
        mounted = lambda a: {a[i + 1] for i, x in enumerate(a) if x in ("--ro-bind", "--bind")}
        online, offline = mounted(self.sb.argv(["x"], network=True)), mounted(self.sb.argv(["x"]))
        host = {str(d) for d in verify.git_dirs()}
        if verify.SHARED_MAP_CACHE.is_dir():
            host.add(str(verify.SHARED_MAP_CACHE))
        if verify.shutil.which("gitleaks"):
            host.add(verify.shutil.which("gitleaks"))
        if not host:
            self.skipTest("no git directory, map cache or gitleaks to mount")
        self.assertTrue(host <= offline)
        self.assertFalse(host & online)
        self.sb.argv(["x"], network=True)
        self.assertNotIn("SINGULARITY_MAP_CACHE", self.sb.env)

    def test_the_audit_is_off_without_network_only(self) -> None:
        self.sb.argv(["x"], network=True)
        self.assertNotIn("NuGetAudit", self.sb.env)
        self.sb.argv(["x"])
        self.assertEqual(self.sb.env["NuGetAudit"], "false")

    def test_secrets_of_the_host_are_not_visible(self) -> None:
        for rel in (".ssh", ".config", ".codex", ".local/state"):
            rc, _ = self.sb.run(["/bin/ls", str(Path.home() / rel)], timeout=30)
            self.assertNotEqual(rc, 0, rel)

    def test_the_package_folder_is_removed_after_main(self) -> None:
        folder = verify.package_folder()
        self.assertTrue(folder.is_dir())
        with mock.patch.object(verify, "run", return_value=0):
            verify.main()
        self.assertFalse(folder.exists())


LAB_DLL = verify.ROOT / "src/Singularity.Lab/bin/Release/net10.0/Singularity.Lab.dll"


def _selftest_possible() -> bool:
    has_dotnet = verify.shutil.which("dotnet") or (Path.home() / ".dotnet" / "dotnet").exists()
    return bool(has_dotnet) and LAB_DLL.exists() and _bwrap_works()


@unittest.skipUnless(_selftest_possible(), "needs bwrap, dotnet and a built Lab")
class SelftestInSandbox(unittest.TestCase):
    def test_lab_selftest_passes_without_network(self) -> None:
        dn = verify.dotnet()
        rc, out = verify.make_sandbox(dn).run([dn, str(LAB_DLL), "selftest"], timeout=900)
        self.assertEqual(rc, 0, out[-1500:])


if __name__ == "__main__":
    unittest.main()
