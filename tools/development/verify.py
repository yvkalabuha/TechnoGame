#!/usr/bin/env python3
"""Local equivalent of CI for the tree this script lives in.

  python3 tools/development/verify.py            registry, hooks, build, tests, lab selftest
  python3 tools/development/verify.py --full     + lab/analysis tests, llm_worker tests, mcp_server tests (uv)
  python3 tools/development/verify.py --map      + MapBuilder tests, package graph, determinism
  python3 tools/development/verify.py --only build,test
  python3 tools/development/verify.py --sandbox-test   every step but those in UNSANDBOXED runs in bwrap (land.py)
  python3 tools/development/verify.py --db       + the PostgreSQL tool tests, outside the sandbox (TASK-0241, #639)

Run it in a clean worktree of the commit you want to check (land.py does that).
Exit code 0 only if every step passed. Each step prints one line; a failed
step prints the tail of its output.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHARED_MAP_CACHE = Path.home() / ".cache" / "singularity" / "map"
KNOWN_STEPS = frozenset({"restore_map", "geo", "registry", "platform", "py_security", "restore", "build", "test", "bench", "selftest",
                          "analysis", "llm_worker", "mcp_server", "db", "map-packages", "map-tests", "map-determinism"})
# The tests that need a local PostgreSQL (they skip themselves without a server); no database in CI (#639).
DB_TESTS = ("test_kb_db", "test_kb_structure", "test_metrics")
DB_SKIP_RC = 3  # the probe's exit code for "no server"
# Environment of the db step: no host secrets, only what psql and the tests need.
DB_ENV_KEYS = ("PATH", "HOME", "USER", "LOGNAME", "LANG", "LC_ALL", "TMPDIR", "PGHOST", "PGPORT", "PGUSER", "PGPASSFILE")
MAP_STEPS = ("geo", "map-packages", "map-tests", "map-determinism")
MAP_TESTS_PROJECT = "tests/Singularity.MapBuilder.Tests/Singularity.MapBuilder.Tests.csproj"  # references MapBuilder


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


def git_dirs() -> list[Path]:
    """The git directories of a linked worktree (its own and the common one): read-only, so that git works inside."""
    marker = ROOT / ".git"
    if not marker.is_file():
        return []  # a normal checkout has .git inside the tree, already bound
    dirs: list[Path] = []
    for line in marker.read_text(encoding="utf-8").splitlines():
        if line.startswith("gitdir:"):
            own = Path(line.split(":", 1)[1].strip())
            dirs.append(own)
            common = own / "commondir"
            if common.is_file():
                dirs.append((own / common.read_text(encoding="utf-8").strip()).resolve())
    return [d for d in dirs if d.is_dir()]


def make_sandbox(dotnet_path: str):
    """bwrap sandbox of the steps (TASK-0224, 0227, 0235): no network, an empty $HOME, ~/.dotnet and the host NuGet
    packages read-only, the tree and the per-run package folder writable (see PackageSandbox). Read-only too: what
    the Python steps need (map cache, gitleaks, the git directories of a worktree, an interpreter under $HOME).
    Raises when bwrap is missing: the step never runs unsandboxed."""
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
    map_cache = Path(os.environ.get("SINGULARITY_MAP_CACHE") or SHARED_MAP_CACHE)
    gitleaks = shutil.which("gitleaks")  # the leak-guard tests of the platform step run it
    # Read-only mounts of the steps without network: map cache, gitleaks, the git directories of a worktree.
    host_ro = [p for p in (map_cache, Path(gitleaks) if gitleaks else None, *git_dirs()) if p and p.exists()]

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
                self.env.pop("NuGetAudit", None)
                self.env.pop("SINGULARITY_MAP_CACHE", None)
            else:
                self.env["NuGetAudit"] = "false"  # the vulnerability audit needs the network
                if map_cache.is_dir():
                    self.env["SINGULARITY_MAP_CACHE"] = str(map_cache)
            at = a.index("--chdir")
            # The package steps run branch code with network: they see none of the host data of the offline steps.
            offline = [] if network else [x for p in host_ro for x in ("--ro-bind", str(p), str(p))]
            a[at:at] = ["--bind" if network else "--ro-bind", str(fresh), str(fresh), *offline]
            return a

    extra = [] if inside else [real]  # an SDK elsewhere must be visible, read-only
    py_home = Path(sys.prefix).resolve()
    if py_home.is_relative_to(home):
        extra.append(py_home)
    sb = PackageSandbox(ROOT, extra_ro=extra)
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


# Every step runs code of the tree (MSBuild targets, test and Lab binaries, the Python tests): with --sandbox-test
# all of them go through the sandbox (TASK-0224, 0227, 0235 for DEBT-0148) unless named here with the reason.
UNSANDBOXED: dict[str, str] = {
    # uv takes a lock inside its cache (11 GB here: no copy) and bwrap 0.6.1 has no overlay for a writable view;
    # a writable bind would let code of the tree poison the cache of later host runs. Needs an owner decision.
    "mcp_server": "uv writes a lock into its host cache",
    # the sandbox has no network and no socket of the local server: that is why the platform step skips these tests
    "db": "needs the local PostgreSQL socket (#639)",
}
# The steps that fetch packages: the only ones with network (still inside bwrap).
NETWORK_STEPS = frozenset({"restore", "restore_map"})


def dotnet_for(cmd: list[str]) -> str:
    """The dotnet of a step: its own command, or the one on this host for a step that runs it from Python (geo, map-*)."""
    if Path(cmd[0]).name == "dotnet":
        return cmd[0]
    found = shutil.which("dotnet") or str(Path.home() / ".dotnet" / "dotnet")
    return found if Path(found).exists() else cmd[0]


STEP_TIMEOUT_S = {"bench": 300}  # a measurement must not hold a landing for the default hour
DEFAULT_TIMEOUT_S = 3600


def execute(name: str, cmd: list[str], env: dict, sandbox_test: bool) -> tuple[int, str]:
    """(returncode, output) of one step. With the sandbox asked, every step not in UNSANDBOXED goes through it."""
    if sandbox_test and name not in UNSANDBOXED:
        try:
            return make_sandbox(dotnet_for(cmd)).run(cmd, timeout=STEP_TIMEOUT_S.get(name, DEFAULT_TIMEOUT_S), network=name in NETWORK_STEPS)
        except Exception as ex:  # no bwrap, no namespaces: fail, never fall back to an unsandboxed run
            return 1, f"sandboxed {name} step unavailable: {type(ex).__name__}: {ex}"
    try:
        r = subprocess.run(cmd, cwd=ROOT, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           timeout=STEP_TIMEOUT_S.get(name))
    except subprocess.TimeoutExpired as ex:
        return 1, f"step {name} timed out after {ex.timeout} s"
    return r.returncode, r.stdout


TICK_RE = re.compile(r"6 monthly system\(s\): empty days ([\d.,]+) ms")


def tick_us(output: str) -> float | None:
    """Microseconds of the empty-day tick benchmark from its test output (printed before the 1 ms assert)."""
    m = TICK_RE.search(output)
    try:
        return round(float(m.group(1).replace(",", ".")) * 1000, 1) if m else None
    except ValueError:
        return None


def db_env(env: dict) -> dict:
    """The environment of the db step: a filtered copy of the host one."""
    out = {k: v for k, v in env.items() if k in DB_ENV_KEYS or k.startswith("SINGULARITY_KB_")}
    out["DOTNET_CLI_UI_LANGUAGE"] = "en"
    return out


def db_probe(env: dict) -> tuple[int, str]:
    """(0, '') when the local PostgreSQL answers, (DB_SKIP_RC, '') when it does not, else (rc, output) of a broken probe."""
    code = ("import sys; sys.path.insert(0, 'tools/development'); import kb_db; "
            f"sys.exit(0 if kb_db.available() else {DB_SKIP_RC})")
    r = subprocess.run([sys.executable, "-I", "-c", code], cwd=ROOT, env=db_env(env), text=True,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return r.returncode, r.stdout


def db_host_answers(env: dict) -> bool:
    """Whether the local PostgreSQL answers psql, asked here and not through kb_db of the tree under test."""
    psql = shutil.which("psql", path=db_env(env).get("PATH"))
    if not psql:
        return False
    sock = env.get("SINGULARITY_KB_SOCKET") or "/var/run/postgresql"
    try:
        r = subprocess.run([psql, "-X", "-w", "-At", "-h", sock, "-d", "postgres", "-c", "select 1"], env=db_env(env),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0


def steps(full: bool, with_map: bool, only: frozenset[str] = frozenset(),
          sandbox: bool = False, with_db: bool = False) -> list[tuple[str, list[str]]]:
    """The plan. With `sandbox` the package restore is its own step and `build` runs with --no-restore."""
    py = sys.executable

    def want(*names: str) -> bool:
        return not only or any(n in only for n in names)

    out: list[tuple[str, list[str]]] = []
    # The map projects are built by geo and the map-* steps: their packages come from a restore step of their own.
    if sandbox and want("geo", "restore_map") or sandbox and with_map and want(*MAP_STEPS):
        out.append(("restore_map", [dotnet(), "restore", MAP_TESTS_PROJECT, "-v", "q", "-nologo"]))
    if want("geo"):  # arcs.bin is generated (ADR-0011 section 5); the client and its tests read it
        out.append(("geo", [py, "tools/map/ensure_geo.py"]))
    out += [
        ("registry", [py, "tools/development/registry.py", "check"]),
        # The platform tests of CI (hooks, errors, kb_db, kb_structure, land.py guards, verify.py ...); the database
        # tests skip without PostgreSQL. One run replaces the separate steps that ran the same files (DEBT-0149).
        ("platform", [py, "-m", "unittest", "discover", "-s", "tools/development", "-p", "test_*.py"]),
        ("py_security", [py, "tools/development/py_security_check.py"]),  # TASK-0228
    ]
    if want("build", "test", "bench", "selftest"):  # .NET is resolved only when a step needs it
        dn = dotnet()
        if sandbox and want("build", "restore"):
            out.append(("restore", [dn, "restore", "Singularity.sln", "-v", "q", "-nologo"]))
        out += [
            ("build", [dn, "build", "Singularity.sln", "-c", "Release", "-v", "q", "-nologo",
                       *(["--no-restore"] if sandbox else [])]),
            ("test", [dn, "test", "Singularity.sln", "-c", "Release", "--no-build", "-v", "q", "-nologo"]),
            # Game speed (#653): the empty-tick benchmark of the Kernel tests, inside the sandbox like the test step.
            # It never fails verify (a noisy host breaks its 1 ms assert); run() prints the number.
            ("bench", ["/usr/bin/env", "SINGULARITY_BENCH=1", dn, "test", "tests/Singularity.Kernel.Tests", "-c", "Release",
                       "--no-build", "-nologo", "--filter", "FullyQualifiedName~EmptyDays_OfASliceRun_Under1Ms",
                       "--logger", "console;verbosity=detailed"]),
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
    if with_db or "db" in only:  # never in the default plan: it needs a local server
        out.append(("db", [py, "-c", "import sys, unittest; sys.path.insert(0, 'tools/development'); unittest.main(module=None)", *DB_TESTS]))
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
    ap.add_argument("--db", action="store_true",
                    help="also the PostgreSQL tool tests, outside the sandbox; skipped when no local server answers")
    ap.add_argument("--only", help="comma-separated step names")
    ap.add_argument("--sandbox-test", action="store_true",
                    help="run the dotnet restore/build/test/selftest steps in bwrap: no network (restore only), "
                         "empty $HOME (land.py passes it)")
    args = ap.parse_args()

    env = dict(os.environ)
    env.setdefault("DOTNET_CLI_UI_LANGUAGE", "en")
    env.pop("SINGULARITY_SANDBOX_ROOT", None)  # land.py's pointer is for make_sandbox only: the steps test the tree's own sandbox
    if "SINGULARITY_MAP_CACHE" not in env and SHARED_MAP_CACHE.is_dir():
        env["SINGULARITY_MAP_CACHE"] = str(SHARED_MAP_CACHE)

    wanted = set(args.only.split(",")) if args.only else set()
    if wanted - KNOWN_STEPS:
        print(f"verify: unknown step(s) in --only: {', '.join(sorted(wanted - KNOWN_STEPS))}; known: {', '.join(sorted(KNOWN_STEPS))}")
        return 2
    if args.sandbox_test and "build" in wanted:
        wanted.add("restore")  # the sandboxed build has --no-restore
    if args.sandbox_test and wanted & set(MAP_STEPS):
        wanted.add("restore_map")  # the map projects are restored in a step of their own
    plan = steps(args.full, args.map, frozenset(wanted), args.sandbox_test, args.db)
    if args.only:
        plan = [s for s in plan if s[0] in wanted]
    failed: list[str] = []
    print(f"verify: {ROOT}")
    for name, cmd in plan:
        t0 = time.time()
        if name == "db":
            prc, pout = db_probe(env)
            if prc == DB_SKIP_RC and db_host_answers(env):  # a branch must not turn the step into a green skip
                print(f"  FAIL {name:<16} the server answers psql but kb_db.available() says no")
                failed.append(name)
                continue
            if prc == DB_SKIP_RC:
                print(f"  SKIP {name:<16} db: skipped, no server")
                continue
            if prc != 0:
                print(f"  FAIL {name:<16} probe of the server failed")
                print("\n".join("       " + l for l in [x for x in pout.splitlines() if x.strip()][-25:]))
                failed.append(name)
                continue
            env_run = db_env(env)
        else:
            env_run = env
        # DEBT-0060: one Lab selftest check is load-sensitive; retry it until the debt is closed.
        tries = 3 if name == "selftest" else 1
        for attempt in range(tries):
            rc, output = execute(name, cmd, env_run, args.sandbox_test)
            if rc == 0:
                break
        took = time.time() - t0
        if name == "bench":  # a measurement, not a check: its result and exit code never fail verify
            us = tick_us(output)
            print(f"  {'OK  ' if us is not None else 'SKIP'} {name:<16} {took:6.1f} s" if us is not None
                  else f"  SKIP {name:<16} no tick number in the output", flush=True)
            if us is not None:
                print(f"  bench tick_us={us}", flush=True)
            continue
        ok = rc == 0
        print(f"  {'OK  ' if ok else 'FAIL'} {name:<16} {took:6.1f} s", flush=True)
        if not ok:
            failed.append(name)
            tail = [l for l in output.splitlines() if l.strip()][-25:]
            print("\n".join("       " + l for l in tail))
            if name in ("restore", "restore_map", "build"):
                break  # nothing after a failed build is meaningful
    if failed:
        print(f"verify: FAILED ({', '.join(failed)})")
        return 1
    print("verify: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
