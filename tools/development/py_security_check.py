#!/usr/bin/env python3
"""Static security patterns in our own Python tools (TASK-0228, audit 2026-11-30 G12/P7).

  python3 tools/development/py_security_check.py          scan tools/**, .githooks/**, .claude/hooks/**
  python3 tools/development/py_security_check.py PATH...  scan given files or directories
  --root DIR   repository root (default: the checkout this script lives in); CI runs a copy of the script taken
               from main, so it must be told where the checked tree is.

AST only, no new dependencies. Flags: subprocess with shell=True, os.system/os.popen, eval/exec,
pickle/marshal loads, yaml.load without a safe loader, tempfile.mktemp, verify=False.
A reviewed exception is a line of EXCEPTIONS_FILE: "<relpath>:<line> <rule> -- <reason>"; every line needs
a reason, and an exception that no longer matches a finding is itself an error (no stale allowances).
Scanning zero files is an error. Exit 0 when clean.
"""
from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DIRS = ("tools", ".githooks", ".claude/hooks")
EXCEPTIONS_FILE = Path(__file__).with_name("py_security_exceptions.txt")
SUBPROCESS_FUNCS = {"run", "Popen", "call", "check_call", "check_output"}
# These two always use a shell.
ALWAYS_SHELL = {"subprocess.getoutput", "subprocess.getstatusoutput"}
UNSAFE_YAML = {"yaml.unsafe_load", "yaml.unsafe_load_all", "yaml.full_load", "yaml.full_load_all"}
MIN_PY_FOR_ALL = (3, 12)
SAFE_YAML = {"SafeLoader", "CSafeLoader", "BaseLoader"}
SKIP_PARTS = {".venv", "node_modules", "__pycache__", ".cache", "bin", "obj"}


def _dotted(node: ast.AST) -> str:
    """'a.b.c' for a Name/Attribute chain, '' otherwise."""
    parts: list[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return ""


def _aliases(tree: ast.AST) -> dict[str, str]:
    """Local name -> dotted origin, from import statements anywhere in the module."""
    m: dict[str, str] = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                if a.asname:
                    m[a.asname] = a.name
                else:
                    top = a.name.split(".")[0]
                    m[top] = top
        elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
            for a in n.names:
                m[a.asname or a.name] = f"{n.module}.{a.name}"
    return m


def _resolve(node: ast.AST, aliases: dict[str, str]) -> str:
    """Dotted call name with the first component replaced by what it was imported as."""
    name = _dotted(node)
    head, dot, rest = name.partition(".")
    return aliases.get(head, head) + dot + rest


def _kw(call: ast.Call, name: str) -> ast.expr | None:
    for k in call.keywords:
        if k.arg == name:
            return k.value
    return None


def _is_true(node: ast.expr | None) -> bool:
    # A non-constant shell= value cannot be shown safe, so it counts as a finding too.
    return node is not None and not (isinstance(node, ast.Constant) and node.value in (False, None, 0))


def scan_source(source: str, filename: str = "<string>") -> list[tuple[int, str, str]]:
    """[(line, rule, message)] for one module; SyntaxError is reported as a finding."""
    try:
        tree = ast.parse(source, filename)
    except SyntaxError as ex:
        # Newer syntax (PEP 695 in tools/mcp_server) does not parse on an old interpreter: CI (3.12) scans it.
        if sys.version_info < MIN_PY_FOR_ALL:
            print(f"py_security_check: SKIP {filename}: not parseable on Python {sys.version_info.major}.{sys.version_info.minor}")
            return []
        return [(ex.lineno or 0, "syntax", f"cannot parse: {ex.msg}")]
    found: list[tuple[int, str, str]] = []
    aliases = _aliases(tree)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = _resolve(node.func, aliases)
        short = name.rsplit(".", 1)[-1]
        line = node.lineno
        if name.startswith("subprocess.") and short in SUBPROCESS_FUNCS and _is_true(_kw(node, "shell")):
            found.append((line, "shell-true", f"{name}(shell=...) runs through a shell"))
        if name in ALWAYS_SHELL:
            found.append((line, "shell-true", f"{name} always runs through a shell"))
        if name in UNSAFE_YAML:
            found.append((line, "yaml-load", f"{name} builds arbitrary objects"))
        if name in ("os.system", "os.popen"):
            found.append((line, "os-shell", f"{name} runs through a shell"))
        if name in ("eval", "exec"):
            found.append((line, "eval-exec", f"{name} runs dynamic code"))
        if name in ("pickle.load", "pickle.loads", "pickle.Unpickler", "marshal.load", "marshal.loads",
                    "cPickle.load", "cPickle.loads", "dill.load", "dill.loads"):
            found.append((line, "unsafe-deserialize", f"{name} executes data from the input"))
        if name in ("yaml.load", "yaml.load_all"):
            loader = _kw(node, "Loader") or (node.args[1] if len(node.args) > 1 else None)
            if loader is None or _resolve(loader, aliases).rsplit(".", 1)[-1] not in SAFE_YAML:
                found.append((line, "yaml-load", f"{name} without a safe loader"))
        if name == "tempfile.mktemp":
            found.append((line, "mktemp", "tempfile.mktemp is racy; use mkstemp or NamedTemporaryFile"))
        verify = _kw(node, "verify")
        if isinstance(verify, ast.Constant) and verify.value is False:
            found.append((line, "verify-false", "TLS verification disabled"))
    return sorted(set(found))


def load_exceptions(path: Path) -> tuple[dict[tuple[str, int, str], str], list[str]]:
    allowed: dict[tuple[str, int, str], str] = {}
    errors: list[str] = []
    if not path.exists():
        return allowed, errors
    for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        text = raw.strip()
        if not text or text.startswith("#"):
            continue
        head, sep, reason = text.partition(" -- ")
        parts = head.split()
        loc, _, ln = (parts[0] if parts else "").rpartition(":")
        if not sep or not reason.strip() or len(parts) != 2 or not loc or not ln.isdigit():
            errors.append(f"{path.name}:{n}: expected '<relpath>:<line> <rule> -- <reason>'")
            continue
        allowed[(loc, int(ln), parts[1])] = reason.strip()
    return allowed, errors


def iter_files(targets: list[Path]) -> list[Path]:
    files: list[Path] = []
    for t in targets:
        if t.is_file():
            files.append(t)
        elif t.is_dir():
            files += [p for p in t.rglob("*.py") if not SKIP_PARTS.intersection(p.relative_to(t).parts)]
    return sorted(set(files))


def check(targets: list[Path], exceptions: Path = EXCEPTIONS_FILE, base: Path = ROOT) -> list[str]:
    """Problem lines for the targets; empty when clean. Zero files found is a problem (a wrong root scans nothing)."""
    allowed, problems = load_exceptions(exceptions)
    used: set[tuple[str, int, str]] = set()
    files = iter_files(targets)
    if not files:
        problems.append("no Python files found in " + ", ".join(str(t) for t in targets))
    for f in files:
        try:
            rel = f.resolve().relative_to(base.resolve()).as_posix()
        except ValueError:
            rel = f.as_posix()
        for line, rule, msg in scan_source(f.read_text(encoding="utf-8", errors="replace"), rel):
            key = (rel, line, rule)
            if key in allowed:
                used.add(key)
            else:
                problems.append(f"{rel}:{line}: [{rule}] {msg}")
    for key in sorted(set(allowed) - used):
        problems.append(f"{exceptions.name}: stale exception {key[0]}:{key[1]} {key[2]} (no such finding)")
    return problems


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("paths", nargs="*", help="files or directories (default: the standard directories under --root)")
    ap.add_argument("--root", default=str(ROOT), help="repository root of the tree to check")
    args = ap.parse_args(argv)
    root = Path(args.root).resolve()
    targets = [Path(a) for a in args.paths] or [root / d for d in DEFAULT_DIRS]
    problems = check(targets, base=root)
    if args.paths:  # a partial scan cannot tell a stale exception from an unscanned file
        problems = [p for p in problems if "stale exception" not in p]
    for p in problems:
        print(p)
    print(f"py_security_check: {'FAILED' if problems else 'OK'} ({len(problems)} problem(s))")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
