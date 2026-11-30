#!/usr/bin/env python3
"""PreToolUse hook for Bash.

Allow-list mode (read-only agents' frontmatter): allows only commands that start with an allowed prefix and
contain no shell chaining, redirection or substitution.
  guard_bash.py --agent reviewer --allow 'git diff' --allow 'dotnet test'

--deny-db mode (settings.json, every Bash call): inside a subagent (the hook input carries agent_id) refuses a
direct psql or redis-cli (owner #597: agents read PostgreSQL and Redis only through kb_db.py and metrics.py, Redis
is written only by hooks and tools). The main session is not checked. A psql on a database named kbtest_* passes
when prefixed with SINGULARITY_KB_TEST=1 (tests on a temporary database) or run while the hook's own environment
sets it. Not covered: a psql that passes switches databases from inside (\c, \connect in -c or a file); the hook is
a rule for agents, not a security boundary.
  guard_bash.py --deny-db
The same mode refuses a subagent's client_permit.py grant (TASK-0223, owner #630): only the main session grants a
client permit, after the owner allows a shot batch. Refused: client_permit grant run as a script or module (also inside
bash -c and nested quotes), client_permit.grant or permit_set named in the command text, and a ">" or tee write to
the permit file. Also a rule against mistakes: a Python script file that writes the permit file or calls these
functions itself is not seen here.
"""
import argparse
import os
import re
import shlex

from _common import block, read_input

# "$" and "{" are refused outright in allow-list mode: bash expands $VAR, ${IFS}, $'..' and {a,b} into words that a
# literal check never sees (reviewer, 2026-11-29). Allowed prefixes never need them (the hook's shell expands $HOME in them).
# Glob characters (* ? [) are refused too: a file named "-p..." or "--basetemp=..." in the working tree would turn a
# harmless glob into a denied option after the check (second review, 2026-11-29).
# "@" too: dotnet and MSBuild read a response file "@FILE" whose options the hook never sees.
FORBIDDEN = re.compile(r"[;&|<>`\n\r${*?\[@]")
# A leading "nice" with or without "-n N" (lower CPU priority, owner rule 2026-11-24) is allowed in front of any allowed command.
NICE = re.compile(r"^nice(\s+(-n\s*)?-?\d+)?\s+")
# Allow-list mode: one leading "cd DIR &&" and "git -C DIR" are allowed when DIR is inside the project (main tree or
# a worktree under .claude/worktrees), so that a reviewer can run git and tests in the branch under review (owner
# 2026-11-29). DIR has no spaces; it may sit in one pair of single or double quotes (the REPL "$" quotes every value,
# DEBT-0144), which are removed before the SAFE_DIR check; anything else after "&&" is checked like a plain command.
CD = re.compile(r"^cd[ \t]+('[^']*'|\"[^\"]*\"|\S+)[ \t]+&&[ \t]+(.+)$")
GIT_C = re.compile(r"^git[ \t]+-C[ \t]+('[^']*'|\"[^\"]*\"|\S+)[ \t]+")
# A DIR the shell does not expand: plain path characters only (no $, {}, globs, quotes, operators); "~" only as "~" or
# "~/..." (not ~user, ~+, ~-), and not "-" (cd - goes to $OLDPWD).
SAFE_DIR = re.compile(r"^(~(/[A-Za-z0-9_./-]*)?|[A-Za-z0-9_./][A-Za-z0-9_./-]*)$")
# Options that make an allowed command run a program, write, or read outside the project (reviewer, 2026-11-29):
# pytest --basetemp clears a directory, -p loads any module, -c/--rootdir/--confcutdir/-o read or override config,
# --junitxml/--debug/--log-file/--cache-dir/--report-log write files; git --output writes a file, --no-index compares
# files anywhere, grep -O/--open-files-in-pager runs a program; git branch options that delete, move, copy or set
# branches. Short options are also found inside clusters (-qp, -iO); long ones also as unique prefixes (>= 3 chars).
DENY_ARGS = {"pytest": ("--basetemp", "-p", "-c", "--rootdir", "--confcutdir", "-o", "--override-ini", "--junitxml",
                        "--junit-xml", "--junit-prefix", "--debug", "--log-file", "--cache-dir", "--report-log",
                        "--result-log", "--pyargs", "-W", "--pythonwarnings", "--pdbcls", "--config-file", "--inifile"),
             "git": ("--output", "--no-index", "-O", "--open-files-in-pager"),
             "dotnet": ("-o", "--output", "--results-directory", "--diag", "-bl", "-binaryLogger", "-flp",
                        "-fileLoggerParameters", "-logger", "--logger", "-distributedFileLogger", "-dfl", "-d",
                        "-r", "-l", "--artifacts-path", "-s", "--source", "--configfile", "--packages",
                        "--add-source"),
             "git branch": ("-d", "-D", "-f", "-m", "-M", "-c", "-C", "-u", "--delete", "--force", "--move", "--copy",
                            "--set-upstream-to", "--unset-upstream", "--edit-description", "--track", "--no-track")}

DB_TOOLS = {"psql", "redis-cli"}
SEPS = {";", "&&", "||", "|", "&", "|&", ";;", "(", ")"}
SHELLS = {"bash", "sh", "dash", "zsh"}
SHELL_C = re.compile(r"^-[a-zA-Z]*c[a-zA-Z]*$")
ASSIGN = re.compile(r"^[A-Za-z_]\w*=")
KEYWORDS = {"if", "then", "else", "elif", "while", "until", "do", "!", "{", "}", "function"}
SUBST = re.compile(r"\$\(([^()]*)\)|`([^`]*)`")
KB_TEST = re.compile(r"^SINGULARITY_KB_TEST=.+")
HEREDOC = re.compile(r"(?<!<)<<(?!<)(-?)\s*(\\?)(['\"]?)([A-Za-z_][\w.-]*)\3")

# Command wrappers that run their arguments as a command: options that take a separate value (short letters and long
# names) and the number of positional arguments before the command (timeout DURATION, chrt PRIORITY, taskset MASK).
# Unknown options count as flags (checked against --help of the installed tools). A "-N" number (nice -10) is a flag.
WRAPPERS: dict[str, tuple[str, set[str], int]] = {
    "nice": ("n", {"--adjustment"}, 0),
    "timeout": ("sk", {"--signal", "--kill-after"}, 1),
    "xargs": ("adEILnPs", {"--arg-file", "--delimiter", "--max-lines", "--max-args", "--max-procs", "--max-chars",
                          "--process-slot-var"}, 0),
    "env": ("uCS", {"--unset", "--chdir", "--split-string"}, 0),
    "sudo": ("ughpCDrtUTR", {"--user", "--group", "--host", "--prompt", "--close-from", "--chdir", "--role", "--type",
                             "--other-user", "--command-timeout", "--chroot"}, 0),
    "stdbuf": ("ioe", {"--input", "--output", "--error"}, 0),
    "ionice": ("cn", {"--class", "--classdata"}, 0),
    "chrt": ("TPD", {"--sched-runtime", "--sched-period", "--sched-deadline"}, 1),
    "taskset": ("", set(), 1),
    "exec": ("a", set(), 0),
    "time": ("fo", {"--format", "--output"}, 0),
    "nohup": ("", set(), 0),
    "setsid": ("", set(), 0),
    "builtin": ("", set(), 0),
    "command": ("", set(), 0),
    # watch runs its arguments through "sh -c": db_commands also reads them as one command line (DEBT-0124).
    # -q/--equexit CYCLES is in procps-ng 4.
    "watch": ("nq", {"--interval", "--equexit"}, 0),
}


def skip_wrapper(ws: list[str], i: int) -> tuple[int, str | None]:
    """ws[i] is a wrapper: index of the word after its options and positional arguments, and the string of
    "env -S STRING" (run as a command line) if any. A wrapper that does not run a command (command -v) returns
    len(ws)."""
    name = os.path.basename(ws[i])
    short, long_, npos = WRAPPERS[name]
    nested = None
    i += 1
    while i < len(ws):
        w = ws[i]
        if w == "--":
            i += 1
            break
        if w.startswith("--"):
            key, eq, val = w.partition("=")
            if key in long_ and not eq:
                val = ws[i + 1] if i + 1 < len(ws) else ""
                i += 1
            if name == "env" and key == "--split-string":
                nested = val
            i += 1
        elif w.startswith("-") and len(w) > 1 and not w[1:].isdigit():
            if name == "command" and ("v" in w or "V" in w):
                return len(ws), None
            k = next((j for j in range(1, len(w)) if w[j] in short), None)
            if k is not None:
                val = w[k + 1:]
                if not val:
                    val = ws[i + 1] if i + 1 < len(ws) else ""
                    i += 1
                if name == "env" and w[k] == "S":
                    nested = val
            i += 1
        elif w.startswith("-") and len(w) > 1:
            i += 1  # nice -10
        elif name == "env" and ASSIGN.match(w):
            i += 1
        else:
            break
    while npos and i < len(ws) and not ws[i] == "--":
        i += 1
        npos -= 1
    return i, nested


def strip_heredocs(raw: str) -> tuple[str, str, list[str]]:
    """Cut here-document bodies out of a command line. Returns the lines the shell parses as commands, the text to
    scan for $() and backticks (the commands plus bodies with an unquoted delimiter, which the shell expands) and the
    bodies fed to a shell (bash <<EOF), which are command lines themselves. A body whose delimiter never comes (a
    "<<" inside quotes or $((1<<n))) is put back as command lines: fail closed."""
    cmd_lines: list[str] = []
    expanded: list[str] = []
    shell_bodies: list[str] = []
    pending: list[tuple[str, bool, bool, bool]] = []  # (delimiter, strip leading tabs, expanded, fed to a shell)
    body: list[str] = []
    for line in raw.split("\n"):
        if pending:
            delim, tabs, exp, to_shell = pending[0]
            if (line.lstrip("\t") if tabs else line) == delim:
                pending.pop(0)
                if exp:
                    expanded += body
                if to_shell:
                    shell_bodies.append("\n".join(body))
                body = []
            else:
                body.append(line)
            continue
        cmd_lines.append(line)
        to_shell = any(os.path.basename(w) in SHELLS for w in re.split(r"[\s;&|()]+", line))
        for m in HEREDOC.finditer(line):
            pending.append((m.group(4), m.group(1) == "-", not (m.group(2) or m.group(3)), to_shell))
    cmd_lines += body
    main = "\n".join(cmd_lines)
    return main, "\n".join([main] + expanded), shell_bodies


PSQL_ARG = set("cdfvPhpUoLTFR")
PSQL_LONG_ARG = {"--command", "--dbname", "--file", "--set", "--variable", "--pset", "--host", "--port", "--username",
                 "--output", "--log-file", "--table-attr", "--field-separator", "--record-separator"}


def psql_database(args: list[str]) -> str | None:
    """The database a psql command line connects to (-d, --dbname, first positional, a URI or dbname=)."""
    db = None
    i = 0
    while i < len(args):
        w = args[i]
        if w.startswith("--"):
            key, eq, val = w.partition("=")
            if key in PSQL_LONG_ARG and not eq:
                val = args[i + 1] if i + 1 < len(args) else ""
                i += 1
            if key == "--dbname":
                db = val
        elif w.startswith("-") and len(w) > 1:
            if w[1] in PSQL_ARG:
                val = w[2:]
                if not val:
                    val = args[i + 1] if i + 1 < len(args) else ""
                    i += 1
                if w[1] == "d":
                    db = val
        elif db is None:
            db = w
        i += 1
    if not db:
        return None
    if "://" in db:
        db = db.split("://", 1)[1].split("?", 1)[0]
        return db.rsplit("/", 1)[1] if "/" in db else None
    if "=" in db:
        m = re.search(r"(?:^|\s)dbname\s*=\s*'?([^'\s]+)", db)
        return m.group(1) if m else None
    return db


def kbtest_db(args: list[str]) -> bool:
    db = psql_database(args)
    return bool(db and re.fullmatch(r"kbtest_\w+", db))


def db_commands(raw: str, depth: int = 0, kb_env: bool = False) -> list[str]:
    """Names of psql/redis-cli run as a command in a shell command line: tokenised like the shell, here-document
    bodies cut, leading keywords, assignments and wrappers (with their options) skipped, only the real command word
    checked; "bash -c '...'", "env -S '...'", eval, $(...) and backticks read inside (also within quotes: fail
    closed). An unreadable line falls back to a plain word search (fail closed). A psql on a kbtest_* database passes
    when its leading assignments set SINGULARITY_KB_TEST or kb_env is true (the hook's own environment sets it)."""
    found: list[str] = []
    main, scan, shell_bodies = strip_heredocs(raw)
    if depth < 3:
        for m in SUBST.finditer(scan):
            found += db_commands(m.group(1) if m.group(1) is not None else m.group(2), depth + 1, kb_env)
        for b in shell_bodies:
            found += db_commands(b, depth + 1, kb_env)
    try:
        lex = shlex.shlex(re.sub(r"\\\n", " ", main).replace("\n", " ; "), posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        lex.commenters = ""
        tokens = list(lex)
    except ValueError:
        return found + [m.group(2) for m in re.finditer(r"(^|[^\w.-])(psql|redis-cli)([^\w.-]|$)", main)]
    cmds: list[list[str]] = [[]]
    for t in tokens:
        if t in SEPS:
            cmds.append([])
        else:
            cmds[-1].append(t)
    for ws in cmds:
        while ws and ws[0] in KEYWORDS:
            ws = ws[1:]
        kb_test = kb_env
        i = 0
        while i < len(ws):
            if ASSIGN.match(ws[i]):
                kb_test = kb_test or bool(KB_TEST.match(ws[i]))
                i += 1
            elif os.path.basename(ws[i]) in WRAPPERS:
                if os.path.basename(ws[i]) == "env":
                    kb_test = kb_test or any(KB_TEST.match(w) for w in ws[i + 1:] if ASSIGN.match(w))
                wrapper = os.path.basename(ws[i])
                i, nested = skip_wrapper(ws, i)
                if nested is not None and depth < 3:
                    found += db_commands(nested, depth + 1, kb_env)
                if wrapper == "watch":
                    rest = ws[i:]
                    if depth < 3:
                        found += db_commands(" ".join(rest), depth + 1, kb_test)
                    # a number left over from an option value the table does not know (watch -Z 5 psql) would hide
                    # the command: then the words after it are read as the command line too, through the same parser
                    # (wrappers, a quoted command, the kbtest_ exception; watch grep psql f still passes)
                    if depth < 3 and len(rest) > 1 and re.fullmatch(r"[\d.]+", rest[0]):
                        found += db_commands(" ".join(rest[1:]), depth + 1, kb_test)
            else:
                break
        if i >= len(ws):
            continue
        name = os.path.basename(ws[i])
        if name in DB_TOOLS:
            if not (name == "psql" and kb_test and kbtest_db(ws[i + 1:])):
                found.append(name)
        elif depth < 3 and name in SHELLS:
            rest = ws[i + 1:]
            k = next((j for j, w in enumerate(rest) if SHELL_C.match(w)), None)
            if k is not None and k + 1 < len(rest):
                found += db_commands(rest[k + 1], depth + 1, kb_env)
        elif depth < 3 and name == "eval":
            found += db_commands(" ".join(ws[i + 1:]), depth + 1, kb_env)
    return found


PERMIT_WRITE = re.compile(r"client_permit\.grant\b|\bpermit_set\b|(>|\btee\b)[^;&|\n]*client-launch-ok")


def permit_grant(raw: str) -> bool:
    """True when a command line runs client_permit grant: a word naming client_permit (path or module) followed later in the
    same simple command by the word "grant". Quoted command strings (bash -c, eval, $(...)) are read as words too;
    an unreadable line falls back to a plain text search (fail closed). A Python call of client_permit.grant or
    redis_kv.permit_set and a shell write (>, tee) to the permit file count too."""
    if PERMIT_WRITE.search(raw):
        return True
    try:
        lex = shlex.shlex(re.sub(r"\\\n", " ", raw).replace("\n", " ; "), posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        lex.commenters = ""
        tokens = list(lex)
    except ValueError:
        return bool(re.search(r"client_permit.*\bgrant\b", raw, re.S))
    seen = False
    for t in tokens:
        if t in SEPS:
            seen = False
            continue
        for w in re.split(r"[\s;&|()`$]+", t):  # words inside a quoted command string
            w = re.sub(r"['\"\\]", "", w)  # nested quotes: bash -c "python3 'client_permit.py' 'grant'"
            if re.fullmatch(r"(.*[/.])?client_permit(\.py)?", w):  # a path or a module (-m tools.development.x)
                seen = True
            elif seen and w == "grant":
                return True
    return False


def deny_db(data: dict) -> None:
    if not data.get("agent_id"):
        return
    cmd = (data.get("tool_input") or {}).get("command") or ""
    if permit_grant(cmd):
        block("Blocked (owner #630): agents do not grant client permits. Finish code and tests, report the frames "
              "you need; the Orchestrator asks the owner and grants the permit from the main session.")
    found = db_commands(cmd, kb_env=bool(os.environ.get("SINGULARITY_KB_TEST")))
    if not found:
        return
    block(f"Blocked (owner #597): agents do not run {', '.join(sorted(set(found)))} directly. Read through "
          "python3 tools/development/kb_db.py or metrics.py; Redis is written only by hooks and tools. "
          "A psql test on a temporary kbtest_* database is prefixed with SINGULARITY_KB_TEST=1.")


def denied_arg(cmd: str) -> str | None:
    """The first DENY_ARGS option used by a pytest or git command line (as -x, inside a short cluster, as --opt,
    --opt=value or a unique prefix of --opt)."""
    try:
        words = shlex.split(cmd)
    except ValueError:
        return "unparsable command"
    names = [os.path.basename(w) for w in words[:4]]
    groups = []
    if names[:1] == ["dotnet"]:
        # MSBuild switches also come as /switch and -switch:value
        for w in words[1:]:
            key = re.split(r"[:=]", ("-" + w[1:]) if w.startswith("/") else w, maxsplit=1)[0]
            key = re.sub(r"^(-(?:flp|fl|fileLoggerParameters|fileLogger))[1-9]$", r"\1", key)
            # Any MSBuild property is refused: PreBuildEvent/PostBuildEvent run their value as a shell command, output
            # properties write anywhere (reviewer, 2026-11-29). Use -c for the configuration.
            # Every option starting with p is refused: -p:, -p=, -pX=1, /p:, --prop:, --property (reviewer, 2026-11-29).
            if re.match(r"^(-{1,2}|/)p", w, re.I):
                return "-p:PROPERTY (MSBuild properties and other p-options)"
            if w == "--":
                return "-- (test runner arguments)"
            for o in DENY_ARGS["dotnet"]:
                if key.lower() == o.lower() or (key.startswith("--") and len(key) >= 3 and o.startswith(key)):
                    return o
        return None
    if names[:2] == ["git", "branch"] and "--list" not in words and "-l" not in words:
        takes_value = {"--contains", "--no-contains", "--merged", "--no-merged", "--points-at", "--sort", "--format",
                       "--color", "--column"}
        prev = ""
        for w in words[2:]:
            if w == "--":
                return "a branch name after -- (creates a branch)"
            if not w.startswith("-") and prev not in takes_value:
                return "a branch name (creates a branch)"
            prev = w.split("=", 1)[0] if w.startswith("-") and "=" not in w else ""

    if "pytest" in names:
        groups.append("pytest")
    if names[:1] == ["git"]:
        groups.append("git")
        if names[1:2] == ["branch"]:
            groups.append("git branch")
    for g in groups:
        for w in words[1:]:
            if w == "--":
                break
            if w.startswith("--"):
                key = w.split("=", 1)[0]
                for o in DENY_ARGS[g]:
                    if o.startswith("--") and (key == o or (len(key) >= 3 and o.startswith(key))):
                        return o
            elif w.startswith("-") and len(w) > 1:
                letters = w[1:].split("=", 1)[0]
                for o in DENY_ARGS[g]:
                    if len(o) == 2 and o[1] in letters:
                        return o
    return None


def unquote_dir(word: str) -> str | None:
    """The directory a DIR word names: the word itself, or the text inside one pair of single or double quotes
    (DEBT-0144). None when the word is not exactly one quoted pair (a quote, backslash or another pair inside, a
    word glued to the quotes) or when a quoted DIR starts with "~" (the shell does not expand ~ inside quotes)."""
    if not word or word[0] not in "'\"":
        return word
    try:
        parts = shlex.split(word)
    except ValueError:
        return None
    inner = word[1:-1]
    if (len(word) < 2 or word[-1] != word[0] or len(parts) != 1 or parts[0] != inner or re.search(r"['\"\\]", inner)
            or inner.startswith("~")):
        return None
    return inner


def inside_project(path: str | None) -> bool:
    """True when path (relative to the hook's working directory, ~ expanded) is a SAFE_DIR that resolves inside
    CLAUDE_PROJECT_DIR."""
    if path is None or not SAFE_DIR.fullmatch(path):  # fullmatch: "$" alone also matches before a final newline
        return False
    root = os.path.realpath(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    real = os.path.realpath(os.path.expanduser(path))
    return real == root or real.startswith(root + os.sep)


def outside_path(cmd: str) -> str | None:
    """The first argument that names a path outside the project: any word (option value or positional) that starts with
    "/" or "~", or contains "/" or "..", must resolve inside CLAUDE_PROJECT_DIR (second review, 2026-11-29: pytest and
    unittest would load conftest/test modules from there, dotnet would build or write there). A pytest node id suffix
    ("::Class::test") and an "--opt=" prefix are stripped first."""
    try:
        words = shlex.split(cmd)
    except ValueError:
        return "unparsable command"
    for w in words[1:]:
        if w.startswith("-"):
            if "=" in w:
                w = w.split("=", 1)[1]
            else:
                # a short option with an attached value (-s/tmp/x, -s..): check from the first path-like character
                m = re.search(r"[/~]|\.\.", w)
                if m:
                    w = w[m.start():]
                elif len(w) > 2 and w[1] != "-" and os.path.lexists(w[2:]):
                    w = w[2:]  # -sDIR: an existing file or symlink as the attached value
                else:
                    continue
        w = w.split("::", 1)[0]
        if "://" in w:
            return w  # a URL: a package source or a remote location
        # The word and each part after ":", "=" or "," (html:/tmp/x, a=b=/tmp, x,/tmp) are checked: tools read paths
        # out of such compound values (second review, 2026-11-29).
        for part in [w] + re.split(r"[:=,]", w):
            if not (part.startswith(("/", "~")) or "/" in part or ".." in part or (part and os.path.lexists(part))):
                continue  # a plain word that names no file (a test name, a branch); an existing file may be a symlink
            # Containment by real path only: a git range (main..HEAD, origin/main~2) resolves to a name inside the
            # working directory and passes; "..", "../x", "/tmp", "~root" resolve outside and are refused.
            root = os.path.realpath(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
            real = os.path.realpath(os.path.expanduser(part))
            if not (real == root or real.startswith(root + os.sep)):
                return part
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent", default="agent")
    ap.add_argument("--allow", action="append", default=[])
    # --allow-re: a whole command must match the regex (for commands whose arguments must be fixed, e.g. "bash -n FILE")
    ap.add_argument("--allow-re", action="append", default=[])
    ap.add_argument("--deny-db", action="store_true")
    args = ap.parse_args()
    data = read_input()
    if args.deny_db:
        deny_db(data)
        if not args.allow:
            return
    cmd = ((data.get("tool_input") or {}).get("command") or "").strip()
    # Relative paths are resolved against the shell's real working directory from the hook input, which itself must be
    # inside the project (second review, 2026-11-29); without the field the hook's own directory is used.
    cwd = data.get("cwd")
    if cwd:
        root = os.path.realpath(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
        real_cwd = os.path.realpath(cwd)
        if not (real_cwd == root or real_cwd.startswith(root + os.sep)):
            block(f"Blocked: {args.agent} may run commands only from inside the project or its worktrees.")
        os.chdir(real_cwd)
    m = CD.match(cmd)
    if m:
        d = unquote_dir(m.group(1))
        if not inside_project(d):
            block(f"Blocked: {args.agent} may cd only into the project or its worktrees.")
        try:
            os.chdir(os.path.realpath(os.path.expanduser(d)))  # relative paths after "cd DIR &&" are DIR-relative
        except OSError:
            pass  # no such directory: the shell's cd fails and "&&" stops the command
        cmd = m.group(2).strip()
    cmd = NICE.sub("", cmd, count=1)
    m = GIT_C.match(cmd)
    if m:
        d = unquote_dir(m.group(1))
        if not inside_project(d):
            block(f"Blocked: {args.agent} may use git -C only inside the project or its worktrees.")
        try:
            os.chdir(os.path.realpath(os.path.expanduser(d)))  # git resolves later paths from DIR
        except OSError:
            pass
        cmd = "git " + cmd[m.end():]
    if FORBIDDEN.search(cmd):
        block(f"Blocked: {args.agent} may not use shell operators or line breaks (; & | < > ` $() newline).")
    bad = denied_arg(cmd)
    if bad:
        block(f"Blocked: {args.agent} may not use {bad} here (writes or reads outside the project).")
    if not (any(cmd == p or cmd.startswith(p + " ") for p in args.allow)
            or any(re.fullmatch(r, cmd) for r in args.allow_re)):
        block(f"Blocked: {args.agent} may run only: {', '.join(args.allow + args.allow_re)}.")
    out = outside_path(cmd)
    if out:
        block(f"Blocked: {args.agent} may name only paths inside the project or its worktrees ({out}).")


if __name__ == "__main__":
    main()
