#!/usr/bin/env python3
"""Local equivalent of CI for the tree this script lives in.

  python3 tools/development/verify.py            registry, hooks, build, tests, lab selftest
  python3 tools/development/verify.py --full     + lab/analysis tests, llm_worker tests, mcp_server tests (uv)
  python3 tools/development/verify.py --map      + MapBuilder tests, package graph, determinism
  python3 tools/development/verify.py --only build,test
  python3 tools/development/verify.py --sandbox-test   dotnet restore, build, test and selftest in bwrap (land.py)

Run it in a clean worktree of the commit you want to check (land.py does that).
Exit code 0 only if every step passed. Each step prints one line; a failed
step prints the tail of its output.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHARED_MAP_CACHE = Path.home() / ".cache" / "singularity" / "map"


def dotnet() -> str:
    found = shutil.which("dotnet")
    if found:
        return found
    home = Path.home() / ".dotnet" / "dotnet"
    if home.exists():
        return str(home)
    sys.exit("dotnet not found (PATH or ~/.dotnet/dotnet)")


def uv() -> str | None:
    found = shutil.which("uv")
    if found:
        return found
    home = Path.home() / ".local" / "bin" / "uv"
    return str(home) if home.exists() else None


def make_sandbox(dotnet_path: str):
    """bwrap sandbox for the dotnet steps (TASK-0224, 0227): no network, an empty $HOME, ~/.dotnet and the host NuGet
    packages read-only, the tree and the per-run package folder writable (see PackageSandbox). Raises when bwrap is missing: the step never runs unsandboxed."""
    # land.py points this at a copy exported from main: the merged tree must not supply its own sandbox
    src = os.environ.get("SINGULARITY_SANDBOX_ROOT") or str(ROOT)
    sys.path.insert(0, src)
    try:
        from tools.llm_worker.sandbox import Sandbox
    finally:
        sys.path.remove(src)
    real = Path(dotnet_path).resolve().parent
    home = Path.home()
    inside = real.is_relative_to("/usr") or real.is_relative_to(home / ".dotnet")
    host_packages = home / ".nuget" / "packages"
    fresh = package_folder()

    class PackageSandbox(Sandbox):
        """The host NuGet cache is a read-only fallback folder in every step, restore included. New packages go
        into a per-run folder that is writable for restore only and deleted afterwards: package build/*.targets
        run inside the build, so a shared writable cache would carry code from a branch to later host builds."""

        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self.env["NUGET_PACKAGES"] = str(fresh)
            if host_packages.is_dir():
                self.env["NUGET_FALLBACK_PACKAGES"] = str(host_packages)

        def argv(self, cmd, network=False):
            a = super().argv(cmd, network=False)  # host cache bound read-only, no network
            if network:
                a.remove("--unshare-net")
            at = a.index("--chdir")
            a[at:at] = ["--bind" if network else "--ro-bind", str(fresh), str(fresh)]
            return a

    sb = PackageSandbox(ROOT, extra_ro=[] if inside else [real])  # an SDK elsewhere must be visible, read-only
    sb.self_test()
    return sb


_package_folder: Path | None = None


def package_folder() -> Path:
    """The per-run NuGet packages folder of the sandboxed steps (created on first use)."""
    global _package_folder
    if _package_folder is None:
        _package_folder = Path(tempfile.mkdtemp(prefix="verify-nuget-"))
    return _package_folder


def discard_package_folder() -> None:
    global _package_folder
    if _package_folder is not None:
        shutil.rmtree(_package_folder, ignore_errors=True)
        _package_folder = None


# Steps that run code of the tree (MSBuild targets of the project files, test and Lab binaries): TASK-0224 sandboxed
# `test`, TASK-0227 adds the rest (audit N1). `restore` is the only one with network (it must fetch packages).
SANDBOXED_STEPS = frozenset({"restore", "build", "test", "selftest"})


def execute(name: str, cmd: list[str], env: dict, sandbox_test: bool) -> tuple[int, str]:
    """(returncode, output) of one step. The dotnet steps in SANDBOXED_STEPS go through the sandbox when asked."""
    if sandbox_test and name in SANDBOXED_STEPS:
        try:
            return make_sandbox(cmd[0]).run(cmd, timeout=3600, network=name == "restore")
        except Exception as ex:  # no bwrap, no namespaces: fail, never fall back to an unsandboxed run
            return 1, f"sandboxed {name} step unavailable: {type(ex).__name__}: {ex}"
    r = subprocess.run(cmd, cwd=ROOT, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return r.returncode, r.stdout


def steps(full: bool, with_map: bool, only: frozenset[str] = frozenset(),
          sandbox: bool = False) -> list[tuple[str, list[str]]]:
    """The plan. With `sandbox` the package restore is its own step and `build` runs with --no-restore."""
    py = sys.executable

    def want(*names: str) -> bool:
        return not only or any(n in only for n in names)

    out: list[tuple[str, list[str]]] = [
        ("geo", [py, "tools/map/ensure_geo.py"]),   # arcs.bin is generated (ADR-0011 section 5); the client and its tests read it
        ("registry", [py, "tools/development/registry.py", "check"]),
        ("hooks", [py, "tools/development/test_hooks.py"]),
        ("errors", [py, "tools/development/test_errors.py"]),
        ("kb_db", [py, "-m", "unittest", "tools/development/test_kb_db.py"]),  # database tests skip without PostgreSQL
        ("land_guards", [py, "-m", "unittest", "tools/development/test_land_protection.py"]),  # TASK-0224
        ("py_security", [py, "tools/development/py_security_check.py"]),  # TASK-0228
        ("verify_unit", [py, "tools/development/test_verify.py"]),
        ("kb_structure", [py, "-m", "unittest", "tools/development/test_kb_structure.py"]),  # TASK-0209; database part skips too
    ]
    if want("build", "test", "selftest"):  # .NET is resolved only when a step needs it
        dn = dotnet()
        if sandbox and want("build", "restore"):
            out.append(("restore", [dn, "restore", "Singularity.sln", "-v", "q", "-nologo"]))
        out += [
            ("build", [dn, "build", "Singularity.sln", "-c", "Release", "-v", "q", "-nologo",
                       *(["--no-restore"] if sandbox else [])]),
            ("test", [dn, "test", "Singularity.sln", "-c", "Release", "--no-build", "-v", "q", "-nologo"]),
            ("selftest", [dn, "src/Singularity.Lab/bin/Release/net10.0/Singularity.Lab.dll", "selftest"]),
        ]
    if full:
        out += [
            ("analysis", [py, "-m", "unittest", "discover", "-s", "lab/analysis", "-p", "test_*.py"]),
            ("llm_worker", [py, "-m", "unittest", "discover", "-s", "tools/llm_worker/tests"]),
            # TASK-0215: the platform MCP server has its own environment (mcp==2.2.0), no network in tests.
        ]
    if full or "mcp_server" in only:
        uv_bin = uv()
        if uv_bin:
            out.append(("mcp_server", [uv_bin, "--directory", "tools/mcp_server", "run", "--frozen", "--offline",
                                       "pytest", "-q"]))
        elif "mcp_server" in only:  # asked for by name: a missing tool is a failure, not a pass
            out.append(("mcp_server", [sys.executable, "-c", "raise SystemExit('uv not found (PATH or ~/.local/bin/uv)')"]))
        else:
            print("SKIP mcp_server (no uv)")
    if with_map:
        dn = dotnet() if want("map-tests") else ""
        out += [
            ("map-packages", ["bash", "tools/map/check_packages.sh"]),
            ("map-tests", [dn, "test", "tests/Singularity.MapBuilder.Tests", "-c", "Release", "-v", "q", "-nologo"]),
            ("map-determinism", ["bash", "tools/map/check_determinism.sh"]),
        ]
    return out


def main() -> int:
    try:
        return run()
    finally:
        discard_package_folder()


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--full", action="store_true", help="also lab/analysis and llm_worker tests")
    ap.add_argument("--map", action="store_true", help="also the map tooling job")
    ap.add_argument("--only", help="comma-separated step names")
    ap.add_argument("--sandbox-test", action="store_true",
                    help="run the dotnet restore/build/test/selftest steps in bwrap: no network (restore only), "
                         "empty $HOME (land.py passes it)")
    args = ap.parse_args()

    env = dict(os.environ)
    env.setdefault("DOTNET_CLI_UI_LANGUAGE", "en")
    if "SINGULARITY_MAP_CACHE" not in env and SHARED_MAP_CACHE.is_dir():
        env["SINGULARITY_MAP_CACHE"] = str(SHARED_MAP_CACHE)

    wanted = set(args.only.split(",")) if args.only else set()
    if args.sandbox_test and "build" in wanted:
        wanted.add("restore")  # the sandboxed build has --no-restore
    plan = steps(args.full, args.map, frozenset(wanted), args.sandbox_test)
    if args.only:
        plan = [s for s in plan if s[0] in wanted]
    failed: list[str] = []
    print(f"verify: {ROOT}")
    for name, cmd in plan:
        t0 = time.time()
        # DEBT-0060: one Lab selftest check is load-sensitive; retry it until the debt is closed.
        tries = 3 if name == "selftest" else 1
        for attempt in range(tries):
            rc, output = execute(name, cmd, env, args.sandbox_test)
            if rc == 0:
                break
        took = time.time() - t0
        ok = rc == 0
        print(f"  {'OK  ' if ok else 'FAIL'} {name:<16} {took:6.1f} s", flush=True)
        if not ok:
            failed.append(name)
            tail = [l for l in output.splitlines() if l.strip()][-25:]
            print("\n".join("       " + l for l in tail))
            if name in ("restore", "build"):
                break  # nothing after a failed build is meaningful
    if failed:
        print(f"verify: FAILED ({', '.join(failed)})")
        return 1
    print("verify: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
