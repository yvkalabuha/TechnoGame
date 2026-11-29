"""Locale CSV shape (DEBT-0095): a field with a comma must be quoted, or the client cuts the message."""
import csv
import unittest
from pathlib import Path

LOCALE = Path(__file__).resolve().parents[2] / "src" / "Singularity.Client.Spike" / "locale"


class LocaleCsvTest(unittest.TestCase):
    def test_every_row_has_the_header_field_count(self):
        for path in sorted(LOCALE.glob("*.csv")):
            with path.open(encoding="utf-8", newline="") as f:
                rows = list(csv.reader(f))
            width = len(rows[0])
            bad = [n for n, r in enumerate(rows, 1) if r and len(r) != width]
            self.assertEqual(bad, [], f"{path.name}: rows with a field count other than {width} (unquoted comma?)")


if __name__ == "__main__":
    unittest.main()
