"""Reconstruct bounded synchronous tool SSE streams; never executes tools."""

import codecs
import io
import json

MAX_BYTES = 16_000_000


def audit_bytes(metadata, chunks):
    """Audit captured SSE bytes without assuming HTTP chunks align with text."""
    if not isinstance(metadata, dict) or "chunks" in metadata:
        raise ValueError("raw SSE requires metadata without inline chunks")
    decoder = codecs.getincrementaldecoder("utf-8")("strict")
    total = 0
    text = io.StringIO()
    for part in chunks:
        if not isinstance(part, bytes):
            raise ValueError("SSE chunks must be bytes")
        total += len(part)
        if total > MAX_BYTES:
            raise ValueError("raw SSE exceeds 16 MB")
        text.write(decoder.decode(part))
    text.write(decoder.decode(b"", final=True))
    return audit({**metadata, "chunks": [text.getvalue().removeprefix("\ufeff")]})


def frames(chunks):
    if not isinstance(chunks, list) or not all(isinstance(x, str) for x in chunks):
        raise ValueError("chunks must be strings")
    text = "".join(chunks).replace("\r\n", "\n").replace("\r", "\n")
    if len(text) > 8_000_000:
        raise ValueError("stream too large")
    if text and not text.endswith("\n\n"):
        raise ValueError("incomplete final SSE event")
    for frame in text.split("\n\n"):
        data = []
        for line in frame.split("\n"):
            if line == "data":
                data.append("")
            elif line.startswith("data:"):
                data.append(line[5:].removeprefix(" "))
        if data:
            yield "\n".join(data)


def audit_responses(b):
    """Validate function-call SSE events with independent delta/done checks."""
    rows = {}
    issues = []
    terminal = False
    rid = None

    def issue(code, index=None):
        issues.append({"code": code, "index": index})

    for payload in frames(b["chunks"]):
        if terminal:
            issue("event_after_end")
            continue
        try:
            e = _read_json(payload)
        except ValueError:
            issue("malformed_event_json")
            continue
        if not isinstance(e, dict):
            issue("malformed_event")
            continue
        typ = e.get("type")
        i = e.get("output_index")
        if typ in (
            "response.function_call_arguments.delta",
            "response.function_call_arguments.done",
        ) or (
            typ in ("response.output_item.added", "response.output_item.done")
            and isinstance(e.get("item"), dict)
            and e["item"].get("type") == "function_call"
        ):
            if type(i) is not int or i < 0:
                raise ValueError("invalid output_index")
        event_rid = e.get("response_id") or (
            e.get("response", {}).get("id") if isinstance(e.get("response"), dict) else None
        )
        if event_rid:
            if rid is not None and rid != event_rid:
                issue("response_id_changed", i)
            rid = event_rid
        if typ in ("response.failed", "response.incomplete", "error"):
            issue("provider_error_or_incomplete", i)
            terminal = True
            continue
        if typ == "response.completed":
            if (
                isinstance(e.get("response"), dict)
                and e["response"].get("status", "completed") != "completed"
            ):
                issue("incomplete_finish", i)
            terminal = True
            continue
        if typ in ("response.output_item.added", "response.output_item.done") and not isinstance(
            e.get("item"), dict
        ):
            issue("malformed_event", i)
            continue
        if typ == "response.output_item.added" and e.get("item", {}).get("type") == "function_call":
            if i in rows:
                issue("duplicate_item", i)
                continue
            item = e["item"]
            arguments = item.get("arguments", "")
            if not isinstance(arguments, str):
                issue("invalid_arguments", i)
                arguments = ""
            rows[i] = {
                "item_id": item.get("id"),
                "id": item.get("call_id"),
                "name": item.get("name"),
                "parts": [arguments],
                "args_done": False,
                "item_done": False,
            }
        elif typ in (
            "response.function_call_arguments.delta",
            "response.function_call_arguments.done",
        ):
            if i not in rows:
                issue("missing_item", i)
                continue
            r = rows[i]
            if r["item_id"] != e.get("item_id"):
                issue("item_id_mismatch", i)
            if r["args_done"] or r["item_done"]:
                issue("argument_event_after_done", i)
                continue
            if typ.endswith(".delta"):
                if not isinstance(e.get("delta"), str):
                    issue("invalid_delta", i)
                else:
                    r["parts"].append(e["delta"])
            else:
                r["args_done"] = True
                if "".join(r["parts"]) != e.get("arguments"):
                    issue("delta_done_mismatch", i)
        elif (
            typ == "response.output_item.done" and e.get("item", {}).get("type") == "function_call"
        ):
            if i not in rows:
                issue("missing_item", i)
                continue
            r = rows[i]
            item = e["item"]
            if r["item_done"]:
                issue("duplicate_item_done", i)
            r["item_done"] = True
            if not r["args_done"]:
                issue("missing_arguments_done", i)
            if any(
                r[rk] != item.get(ik)
                for rk, ik in (("item_id", "id"), ("id", "call_id"), ("name", "name"))
            ):
                issue("final_identity_mismatch", i)
            if "".join(r["parts"]) != item.get("arguments"):
                issue("item_done_mismatch", i)
    if not terminal:
        issue("missing_terminal")
    actual = []
    for i, r in sorted(rows.items()):
        if not r["args_done"] or not r["item_done"]:
            issue("unclosed_item", i)
        if not all(isinstance(r[k], str) and r[k] for k in ("item_id", "id", "name")):
            issue("missing_identity", i)
        try:
            args = _read_json("".join(r["parts"]))
            if not isinstance(args, dict):
                raise ValueError
        except (ValueError, TypeError):
            args = None
            issue("invalid_arguments", i)
        actual.append({"id": r["id"], "name": r["name"], "args": args})
    if len({r["id"] for r in actual}) != len(actual):
        issue("duplicate_id")
    if json.dumps(actual, sort_keys=True) != json.dumps(b["expected"], sort_keys=True):
        issue("expected_calls_mismatch")
    return {"pass": not issues, "calls": actual, "issues": issues, "terminal": terminal}


def _unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate JSON key: {key}")
        obj[key] = value
    return obj


def _finite_number(token):
    import math

    value = float(token)
    if not math.isfinite(value):
        raise ValueError("nonfinite JSON number")
    return value


def _read_json(text):
    import json

    return json.loads(
        text,
        object_pairs_hook=_unique_object,
        parse_constant=_finite_number,
        parse_float=_finite_number,
    )


def audit(b):
    if not isinstance(b, dict):
        raise ValueError("JSON object required")
    mode = b["format"]
    if mode == "responses":
        if not isinstance(b.get("expected"), list):
            raise ValueError("expected list required")
        return audit_responses(b)
    expected = b["expected"]
    if mode not in ("openai", "anthropic") or not isinstance(expected, list):
        raise ValueError("invalid format or expected")
    rows = {}
    terminal = False
    started = False
    finish = False
    issues = []

    def add(code, index=None):
        issues.append({"code": code, "index": index})

    for payload in frames(b["chunks"]):
        if terminal:
            add("event_after_end")
            continue
        if payload == "[DONE]":
            if mode != "openai":
                add("wrong_terminal")
            terminal = True
            continue
        try:
            e = _read_json(payload)
        except ValueError:
            add("malformed_event_json")
            continue
        if not isinstance(e, dict):
            add("malformed_event")
            continue
        if mode == "openai":
            if "error" in e:
                add("provider_error")
                continue
            for c in e.get("choices", []):
                if type(c.get("index", 0)) is not int or c.get("index", 0) != 0:
                    raise ValueError("single choice index 0 supported")
                if finish:
                    add("choice_after_finish")
                if c.get("finish_reason") is not None:
                    finish = True
                    if c["finish_reason"] in ("length", "content_filter"):
                        add("incomplete_finish")
                for t in c.get("delta", {}).get("tool_calls", []):
                    idx = t["index"]
                    if type(idx) is not int or idx < 0:
                        raise ValueError("invalid tool index")
                    r = rows.setdefault(
                        idx, {"id": None, "name": None, "parts": [], "closed": True}
                    )
                    if t.get("type", "function") != "function":
                        raise ValueError("only function calls supported")
                    f = t.get("function", {})
                    for k, v in [("id", t.get("id")), ("name", f.get("name"))]:
                        if v is not None:
                            if r[k] is not None and r[k] != v:
                                add("conflicting_" + k, idx)
                            r[k] = v
                    if "arguments" in f:
                        r["parts"].append(f["arguments"])
        else:
            typ = e.get("type")
            if typ in ("content_block_start", "content_block_delta", "content_block_stop") and (
                type(e.get("index")) is not int or e["index"] < 0
            ):
                raise ValueError("invalid block index")
            if typ == "message_start":
                if started:
                    add("duplicate_start")
                started = True
            elif typ == "error":
                add("provider_error")
            elif typ == "message_delta" and e.get("delta", {}).get("stop_reason") in (
                "max_tokens",
                "refusal",
            ):
                add("incomplete_finish")
            elif typ == "message_stop":
                terminal = True
            elif typ == "content_block_start":
                idx = e["index"]
                c = e["content_block"]
                if c.get("type") == "tool_use":
                    if idx in rows:
                        add("duplicate_block", idx)
                    initial = c.get("input", {})
                    rows[idx] = {
                        "id": c.get("id"),
                        "name": c.get("name"),
                        "parts": [],
                        "initial": initial,
                        "closed": False,
                    }
            elif (
                typ == "content_block_delta"
                and e.get("delta", {}).get("type") == "input_json_delta"
            ):
                idx = e["index"]
                if idx not in rows or rows[idx]["closed"]:
                    add("delta_without_open_block", idx)
                else:
                    rows[idx]["parts"].append(e["delta"]["partial_json"])
            elif typ == "content_block_stop" and e["index"] in rows:
                r = rows[e["index"]]
                if r["closed"]:
                    add("duplicate_stop", e["index"])
                r["closed"] = True
    if not terminal:
        add("missing_terminal")
    if mode == "openai" and not finish:
        add("missing_finish_reason")
    if mode == "anthropic" and not started:
        add("missing_message_start")
    actual = []
    for i, r in sorted(rows.items()):
        if not r["closed"]:
            add("unclosed_block", i)
        if (
            not isinstance(r["id"], str)
            or not r["id"]
            or not isinstance(r["name"], str)
            or not r["name"]
        ):
            add("missing_identity", i)
        try:
            args = _read_json("".join(r["parts"])) if r["parts"] else r.get("initial")
            if not isinstance(args, dict):
                raise ValueError
        except (ValueError, TypeError):
            args = None
            add("invalid_arguments", i)
        actual.append({"id": r["id"], "name": r["name"], "args": args})
    if len({r["id"] for r in actual}) != len(actual):
        add("duplicate_id")
    # Expected order is invocation index order, not arrival order.
    if json.dumps(actual, sort_keys=True) != json.dumps(expected, sort_keys=True):
        add("expected_calls_mismatch")
    return {"pass": not issues, "calls": actual, "issues": issues, "terminal": terminal}


__version__ = "0.2.1"


def main(argv=None):
    import argparse
    import json
    import sys
    from pathlib import Path

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--version", action="version", version=f"streamsuturelab {__version__}")
    output = p.add_mutually_exclusive_group()
    output.add_argument("--summary", action="store_true", help="Print a one-line verdict")
    output.add_argument("--json", action="store_true", help="Print the full JSON report (default)")
    p.add_argument(
        "--sse",
        type=Path,
        metavar="CAPTURE",
        help="Read a raw UTF-8 SSE body. Supply format and expected in the JSON bundle, omitting chunks.",
    )
    p.add_argument("bundle", type=Path)
    a = p.parse_args(argv)
    try:
        if a.bundle.stat().st_size > 16_000_000:
            raise ValueError("input exceeds 16 MB")
        b = _read_json(a.bundle.read_text(encoding="utf-8"))
        if a.sse is not None:
            with a.sse.open("rb") as stream:
                r = audit_bytes(b, iter(lambda: stream.read(65536), b""))
        else:
            r = audit(b)
        if a.summary:
            verdict = "PASS" if r["pass"] else "REVIEW"
            print(
                f"{verdict}  calls={len(r['calls'])}  terminal={r['terminal']}  issues={len(r['issues'])}"
            )
        else:
            print(json.dumps(r, indent=2, ensure_ascii=True, allow_nan=False))
        return 0 if r["pass"] else 1
    except (
        ValueError,
        KeyError,
        TypeError,
        OSError,
        ImportError,
        OverflowError,
        AttributeError,
        IndexError,
        ArithmeticError,
        RecursionError,
    ) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
