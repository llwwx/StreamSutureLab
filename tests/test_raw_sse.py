import json
import unittest
from pathlib import Path
from unittest.mock import patch

from streamsuturelab import audit, audit_bytes


class Captures(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).resolve().parents[1] / "examples"
        self.meta = json.loads((self.root / "expected.json").read_text(encoding="utf8"))
        self.raw = (self.root / "city.sse").read_bytes()

    def test_one_byte_chunks_and_bom(self):
        data = b"\xef\xbb\xbf" + self.raw
        r = audit_bytes(self.meta, (data[i : i + 1] for i in range(len(data))))
        self.assertTrue(r["pass"])
        self.assertEqual(r["calls"], self.meta["expected"])
        self.assertNotIn("chunks", self.meta)

    def test_original_report_for_every_split(self):
        expected = audit({**self.meta, "chunks": [self.raw.decode()]})
        for i in range(len(self.raw) + 1):
            self.assertEqual(audit_bytes(self.meta, [self.raw[:i], self.raw[i:]]), expected)

    def test_incomplete_utf8_and_invalid_chunks(self):
        for data in ([b"\xef\xbb"], [b"\xff"], [b"\xe5", b"\x8f"], ["data"], [1]):
            with self.subTest(data=data), self.assertRaises(ValueError):
                audit_bytes(self.meta, data)

    def test_raw_size_includes_bom_and_newlines(self):
        with patch("streamsuturelab.MAX_BYTES", len(self.raw)):
            self.assertTrue(audit_bytes(self.meta, [self.raw])["pass"])
            with self.assertRaisesRegex(ValueError, "16 MB"):
                audit_bytes(self.meta, [self.raw, b"\n"])

    def test_duplicate_source_and_truncated_frame(self):
        with self.assertRaisesRegex(ValueError, "without inline"):
            audit_bytes(dict(self.meta, chunks=[]), [self.raw])
        with self.assertRaisesRegex(ValueError, "incomplete"):
            audit_bytes(self.meta, [self.raw.rstrip()])

    def test_responses_bad_records_are_findings(self):
        b = json.loads((self.root / "responses-safe.json").read_text(encoding="utf8"))
        first = json.loads(b["chunks"][0].removeprefix("data: "))
        first["item"]["arguments"] = None
        b["chunks"][0] = "data: " + json.dumps(first) + "\n\n"
        b["chunks"].insert(0, 'data: {"type":"response.output_item.added","item":null}\n\n')
        issues = [i["code"] for i in audit(b)["issues"]]
        self.assertEqual(issues, ["malformed_event", "invalid_arguments"])
