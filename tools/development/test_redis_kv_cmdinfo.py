"""The command line under a held lock stays out of Redis (audit C17)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import redis_kv  # noqa: E402


class CmdInfoTest(unittest.TestCase):
    def test_arguments_are_not_stored(self):
        info = redis_kv.cmd_info(["/usr/bin/tool", "--token", "hunter22", "x"])
        self.assertEqual(info["prog"], "tool")
        self.assertEqual(info["argc"], 3)
        self.assertNotIn("hunter22", repr(info))
        self.assertNotIn("cmd", info)

    def test_hash_tells_different_arguments_apart(self):
        a = redis_kv.cmd_info(["t", "a"])["args_sha"]
        self.assertEqual(a, redis_kv.cmd_info(["t", "a"])["args_sha"])
        self.assertNotEqual(a, redis_kv.cmd_info(["t", "b"])["args_sha"])

    def test_capacity_shows_prog_and_short_hash(self):
        import capacity
        info = redis_kv.cmd_info(["/bin/tool", "secret"])
        label = capacity.holder_label(info)
        self.assertEqual(label, f"tool #{info['args_sha'][:6]}")
        self.assertEqual(capacity.holder_label({"branch": "b", **info}), "b")
        self.assertEqual(capacity.holder_label({}), "")


if __name__ == "__main__":
    unittest.main()
