import json
import unittest
from pathlib import Path

from streamsuturelab import audit


def f(n):
    return json.loads(Path("examples/responses-" + n + ".json").read_text(encoding="utf-8"))


class V02(unittest.TestCase):
    def test_responses(self):
        self.assertTrue(audit(f("safe"))["pass"])

    def test_missing_delta(self):
        r = audit(f("broken"))
        self.assertIn("delta_done_mismatch", [x["code"] for x in r["issues"]])
        self.assertFalse(r["pass"])

    def test_missing_done(self):
        b = f("safe")
        b["chunks"].pop(3)
        self.assertFalse(audit(b)["pass"])

    def test_wrong_identity(self):
        b = f("safe")
        b["chunks"][1] = b["chunks"][1].replace("fc1", "fc2")
        self.assertFalse(audit(b)["pass"])
