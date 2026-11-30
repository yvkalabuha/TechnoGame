"""Tests of py_security_check (TASK-0228): each pattern is caught, safe forms pass, exceptions need a reason."""
import tempfile
import unittest
from pathlib import Path

import py_security_check as psc


def rules(src: str) -> list[str]:
    return [r for _, r, _ in psc.scan_source(src)]


class Patterns(unittest.TestCase):
    def test_shell_true(self):
        self.assertEqual(rules("import subprocess\nsubprocess.run('ls', shell=True)"), ["shell-true"])
        self.assertEqual(rules("import subprocess\nsubprocess.Popen(c, shell=flag)"), ["shell-true"])
        self.assertEqual(rules("from subprocess import run\nrun('x', shell=True)"), ["shell-true"])

    def test_shell_false_is_fine(self):
        self.assertEqual(rules("import subprocess\nsubprocess.run(['ls'], shell=False)\nsubprocess.run(['ls'])"), [])

    def test_os_shell(self):
        self.assertEqual(rules("import os\nos.system('x')\nos.popen('y')"), ["os-shell", "os-shell"])

    def test_eval_exec(self):
        self.assertEqual(rules("eval('1')\nexec('x=1')"), ["eval-exec", "eval-exec"])

    def test_unsafe_deserialize(self):
        self.assertEqual(rules("import pickle, marshal\npickle.loads(b)\nmarshal.load(f)"),
                         ["unsafe-deserialize", "unsafe-deserialize"])

    def test_yaml_load(self):
        self.assertEqual(rules("import yaml\nyaml.load(s)"), ["yaml-load"])
        self.assertEqual(rules("import yaml\nyaml.load(s, Loader=yaml.FullLoader)"), ["yaml-load"])
        self.assertEqual(rules("import yaml\nyaml.load(s, Loader=yaml.SafeLoader)"), [])
        self.assertEqual(rules("import yaml\nyaml.safe_load(s)"), [])

    def test_mktemp(self):
        self.assertEqual(rules("import tempfile\ntempfile.mktemp()"), ["mktemp"])
        self.assertEqual(rules("import tempfile\ntempfile.mkstemp()"), [])

    def test_verify_false(self):
        self.assertEqual(rules("requests.get(u, verify=False)"), ["verify-false"])
        self.assertEqual(rules("requests.get(u, verify=True)"), [])


class Exceptions(unittest.TestCase):
    def run_check(self, exc_text: str | None):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            (base / "bad.py").write_text("import os\nos.system('x')\n", encoding="utf-8")
            exc = base / "exc.txt"
            if exc_text is not None:
                exc.write_text(exc_text, encoding="utf-8")
            return psc.check([base / "bad.py"], exc, base)

    def test_finding_without_exception_fails(self):
        self.assertEqual(len(self.run_check(None)), 1)

    def test_exception_with_reason_passes(self):
        self.assertEqual(self.run_check("bad.py:2 os-shell -- fixed string, no input\n"), [])

    def test_exception_without_reason_is_rejected(self):
        problems = self.run_check("bad.py:2 os-shell\n")
        self.assertTrue(any("expected" in p for p in problems))
        self.assertTrue(any("os-shell" in p and "[" in p for p in problems))

    def test_stale_exception_fails(self):
        problems = self.run_check("bad.py:2 os-shell -- ok\nbad.py:9 eval-exec -- gone\n")
        self.assertEqual(len(problems), 1)
        self.assertIn("stale", problems[0])


class Tree(unittest.TestCase):
    def test_current_tree_is_clean(self):
        self.assertEqual(psc.check([psc.ROOT / d for d in psc.DEFAULT_DIRS]), [])


if __name__ == "__main__":
    unittest.main()
