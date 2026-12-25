"""Exercise the checkout as users do and compare both controls with their reports."""

import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

from streamsuturelab import audit, frames, main

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    return json.loads((ROOT / "examples" / (name + ".json")).read_text(encoding="utf8"))


def run_cli(*args):
    return subprocess.run(
        [sys.executable, *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=90,
    )


class TestContract(unittest.TestCase):
    def test_direct_and_module_version(self):
        for command in (["streamsuturelab.py"], ["-m", "streamsuturelab"]):
            p = run_cli(*command, "--version")
            self.assertEqual((p.returncode, p.stdout.strip()), (0, "streamsuturelab 0.2.1"))

    def test_cli_and_saved_reports(self):
        cases = [
            (["examples/safe.json"], "safe-report", 0, "PASS  calls=2  terminal=True  issues=0"),
            (
                ["examples/broken.json"],
                "broken-report",
                1,
                "REVIEW  calls=2  terminal=True  issues=3",
            ),
        ]
        for arguments, report_name, code, summary in cases:
            with self.subTest(arguments=arguments):
                obj = run_cli("-m", "streamsuturelab", *arguments, "--json")
                self.assertEqual(obj.returncode, code, obj.stderr)
                got, expected = json.loads(obj.stdout), load(report_name)

                self.assertEqual(got, expected)
                report = run_cli("streamsuturelab.py", *arguments, "--summary")
                self.assertEqual(report.returncode, code, report.stderr)
                self.assertEqual(report.stdout.strip(), summary)
                for suffix in ("", ".zh-CN"):
                    self.assertIn(
                        summary, (ROOT / f"assets/demo{suffix}.svg").read_text(encoding="utf8")
                    )

    def test_ambiguous_output_mode(self):
        p = run_cli("-m", "streamsuturelab", *["examples/safe.json"], "--summary", "--json")
        self.assertEqual(p.returncode, 2)
        self.assertIn("--summary", p.stderr)

    def test_invalid_input_never_looks_like_a_finding(self):
        valid = (ROOT / "examples" / "safe.json").read_text(encoding="utf8").lstrip()
        extra = [
            '"x":1,"x":2',
            '"x":NaN',
            '"x":Infinity',
            '"x":-Infinity',
            '"x":1e999',
            '"x":{"k":1,"k":2}',
        ]
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "bad.json"
            for payload in (
                "{",
                "{}",
                "null",
                "[]",
                "true",
                *("{" + s + "," + valid[1:] for s in extra),
            ):
                with self.subTest(payload=payload[:30]), redirect_stderr(io.StringIO()) as err:
                    path.write_text(payload, encoding="utf8")
                    self.assertEqual(main([str(path)]), 2)
                    self.assertIn("error:", err.getvalue())
            with path.open("wb") as f:
                f.truncate(16_000_001)
            with redirect_stderr(io.StringIO()) as err:
                self.assertEqual(main([str(path)]), 2)
            self.assertIn("16 MB", err.getvalue())
            self.assertEqual(
                run_cli("-m", "streamsuturelab", str(path.with_name("absent.json"))).returncode, 2
            )

    def test_determinism_and_input_ownership(self):
        for name in ("safe", "broken"):
            b = load(name)
            first = audit(b)
            self.assertEqual(b, load(name))
            self.assertEqual(audit(b), first)
            self.assertEqual(first, load(name + "-report"))


class TestStreamIntegrity(unittest.TestCase):
    def test_chunk_boundaries_do_not_change_calls(self):
        b = load("safe")
        original = audit(b)
        text = "".join(b["chunks"]).replace("\n", "\r\n")
        for n in (1, 2, 5, 23, 100):
            b["chunks"] = [text[i : i + n] for i in range(0, len(text), n)]
            self.assertEqual(audit(b), original)
        self.assertEqual(list(frames([": ping\ndata: a\ndata\ndata: b\n\n"])), ["a\n\nb"])

    def test_responses_golden(self):
        for name in ("responses-safe", "responses-broken"):
            self.assertEqual(audit(load(name)), load(name + "-report"))

    def test_bad_frames(self):
        for chunks in (["x" * 8000001], [None], "raw"):
            with self.assertRaises(ValueError):
                list(frames(chunks))
        for mode in ("openai", "responses"):
            b = {"format": mode, "expected": [], "chunks": ["data: {\n\ndata: []\n\n"]}
            issues = [x["code"] for x in audit(b)["issues"]]
            for code in ("malformed_event_json", "malformed_event", "missing_terminal"):
                self.assertIn(code, issues)

    def test_malformed_argument_objects(self):
        for value in ('{"x":1,"x":2}', '{"x":NaN}', '{"x":Infinity}', "[]"):
            b = load("safe")
            event = json.loads("".join(b["chunks"]).split("\n\n")[0].removeprefix("data: "))
            call = event["choices"][0]["delta"]["tool_calls"][0]
            call["function"]["arguments"] = value
            event["choices"][0].update(delta={"tool_calls": [call]}, finish_reason="tool_calls")
            b["chunks"] = ["data: " + json.dumps(event) + "\n\ndata: [DONE]\n\n"]
            self.assertEqual(audit(b)["issues"][0]["code"], "invalid_arguments")

    def test_responses_identity_order_and_termination(self):
        b = load("responses-safe")
        chunks = b["chunks"]
        variants = [
            (chunks + [chunks[0]], "event_after_end"),
            (chunks[1:], "missing_item"),
            ([chunks[0]] + chunks, "duplicate_item"),
            (chunks[:4] + [chunks[1]] + chunks[4:], "argument_event_after_done"),
            (chunks[:-1], "missing_terminal"),
            (chunks[:5] + chunks[4:], "duplicate_item_done"),
            ([chunks[0].replace('"r"', '"other"')] + chunks[1:], "response_id_changed"),
        ]
        for variant, code in variants:
            with self.subTest(code=code):
                self.assertIn(code, [x["code"] for x in audit(dict(b, chunks=variant))["issues"]])

    def test_anthropic_block_lifecycle(self):
        start = {
            "type": "content_block_start",
            "index": 0,
            "content_block": {"type": "tool_use", "id": "a", "name": "read", "input": {}},
        }
        stop = {"type": "content_block_stop", "index": 0}
        ev = [
            start,
            start,
            stop,
            stop,
            {"type": "content_block_delta", "index": 0, "delta": {"type": "input_json_delta"}},
            {"type": "message_delta", "delta": {"stop_reason": "max_tokens"}},
            {"type": "error"},
            {"type": "message_stop"},
        ]
        b = {
            "format": "anthropic",
            "chunks": ["data: " + json.dumps(x) + "\n\n" for x in ev],
            "expected": [{"id": "a", "name": "read", "args": {}}],
        }
        self.assertEqual(
            [x["code"] for x in audit(b)["issues"]],
            [
                "duplicate_block",
                "duplicate_stop",
                "delta_without_open_block",
                "incomplete_finish",
                "provider_error",
                "missing_message_start",
            ],
        )
        for idx in (-1, True):
            b["chunks"][0] = "data: " + json.dumps(dict(start, index=idx)) + "\n\n"
            with self.assertRaises(ValueError):
                audit(b)

    @staticmethod
    def stream(mode, events):
        return {
            "format": mode,
            "expected": [],
            "chunks": [
                "data: " + (e if isinstance(e, str) else json.dumps(e)) + "\n\n" for e in events
            ],
        }

    def test_responses_errors_and_identity(self):
        added = {
            "type": "response.output_item.added",
            "item": {"type": "function_call", "arguments": "[]"},
        }
        bad_delta = {
            "type": "response.function_call_arguments.delta",
            "output_index": 0,
            "delta": True,
        }
        events = [
            {"type": "response.created"},
            dict(added, output_index=0),
            dict(added, output_index=1),
            bad_delta,
            {
                "type": "response.output_item.done",
                "output_index": 1,
                "item": {"id": "wrong", "type": "function_call", "arguments": "[]"},
            },
            {"type": "response.completed", "response": {"status": "incomplete"}},
        ]
        report = audit(self.stream("responses", events))
        codes = {x["code"] for x in report["issues"]}
        self.assertTrue(
            {
                "invalid_delta",
                "missing_identity",
                "duplicate_id",
                "invalid_arguments",
                "incomplete_finish",
                "final_identity_mismatch",
            }
            <= codes
        )
        for i in (None, True, -1):
            with self.assertRaises(ValueError):
                audit(self.stream("responses", [dict(added, output_index=i)]))
        self.assertEqual(
            audit(self.stream("responses", [{"type": "response.failed"}]))["issues"][0]["code"],
            "provider_error_or_incomplete",
        )

    def test_mixed_openai_events(self):
        tools = [
            {"index": 0, "id": "a", "function": {"name": "read", "arguments": "{}"}},
            {"index": 0, "id": "b", "function": {"name": "write"}},
            {"index": 1, "id": "b", "function": {"arguments": "{}"}},
        ]
        events = [
            {"error": "aborted"},
            {"choices": [{"finish_reason": "length"}, {"delta": {"tool_calls": tools}}]},
            "[DONE]",
            "[DONE]",
        ]
        codes = {x["code"] for x in audit(self.stream("openai", events))["issues"]}
        self.assertTrue(
            {
                "provider_error",
                "incomplete_finish",
                "choice_after_finish",
                "conflicting_id",
                "conflicting_name",
                "missing_identity",
                "duplicate_id",
                "event_after_end",
            }
            <= codes
        )
        for choice in (
            {"index": 1},
            {"delta": {"tool_calls": [{"index": False}]}},
            {"delta": {"tool_calls": [{"index": 0, "type": "file"}]}},
        ):
            with self.assertRaises(ValueError):
                audit(self.stream("openai", [{"choices": [choice]}]))

    def test_unsupported_formats_and_messages(self):
        for mode, expected in (("responses", None), ("unknown", [])):
            with self.assertRaises(ValueError):
                audit({"format": mode, "expected": expected})
        events = [{"type": "message_start"}] * 2 + [
            {"type": "content_block_start", "index": 0, "content_block": {"type": "text"}},
            {"type": "ping"},
            "[DONE]",
        ]
        self.assertEqual(
            [x["code"] for x in audit(self.stream("anthropic", events))["issues"]],
            ["duplicate_start", "wrong_terminal"],
        )

    def test_layered_interfaces(self):
        import io
        from contextlib import redirect_stdout

        from streamsuturelab import main

        args = ["examples/safe.json"]
        with redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(main(args), 0)
        self.assertTrue(json.loads(stream.getvalue())["pass"])
        with redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(main([*args, "--summary"]), 0)
        self.assertTrue(stream.getvalue().startswith("PASS  "))

    def test_json_fraction_is_finite(self):
        from streamsuturelab import _read_json

        self.assertEqual(_read_json('{"value": 1.25}')["value"], 1.25)
