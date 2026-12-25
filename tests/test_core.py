import json
import unittest
from pathlib import Path

from streamsuturelab import audit, frames


def f(name):
    return json.loads(Path("examples/" + name + ".json").read_text(encoding="utf-8"))


class Test(unittest.TestCase):
    def test_safe(self):
        self.assertTrue(audit(f("safe"))["pass"])

    def test_loss(self):
        self.assertFalse(audit(f("broken"))["pass"])

    def test_done(self):
        b = f("safe")
        b["chunks"][2] = b["chunks"][2].replace("data: [DONE]\n\n", "")
        self.assertIn("missing_terminal", [x["code"] for x in audit(b)["issues"]])

    def test_boundaries(self):
        self.assertEqual(list(frames(["da", "ta: x\r", "\n\r\n"])), ["x"])

    def test_truncated(self):
        with self.assertRaises(ValueError):
            list(frames(["data: {}"]))

    def test_anthropic(self):
        e = [
            {"type": "message_start"},
            {
                "type": "content_block_start",
                "index": 0,
                "content_block": {
                    "type": "tool_use",
                    "id": "x",
                    "name": "read",
                    "input": {},
                },
            },
            {
                "type": "content_block_delta",
                "index": 0,
                "delta": {"type": "input_json_delta", "partial_json": '{"p":1}'},
            },
            {"type": "content_block_stop", "index": 0},
            {"type": "message_stop"},
        ]
        b = {
            "format": "anthropic",
            "chunks": ["".join("data: " + json.dumps(x) + "\n\n" for x in e)],
            "expected": [{"id": "x", "name": "read", "args": {"p": 1}}],
        }
        self.assertTrue(audit(b)["pass"])
        e.pop(-2)
        b["chunks"] = ["".join("data: " + json.dumps(x) + "\n\n" for x in e)]
        self.assertFalse(audit(b)["pass"])
