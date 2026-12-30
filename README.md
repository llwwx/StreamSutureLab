<h1 align="center">StreamSutureLab</h1>

<p align="center"><strong>Check each tool’s arguments after the last SSE event.</strong></p>

<p align="center"><strong>English</strong> · <a href="README.zh-CN.md">简体中文</a> · <a href="examples/">Examples</a> · <a href="tests/">Tests</a></p>

<p align="center"><img src="assets/banner.svg" alt="The final fragments for read and find arrive in reverse order." width="960"></p>

**Replay a capture in one minute** · The saved response requests `lookup` for `台北`. Compare the raw UTF-8 body with the [expected call](examples/expected.json) without contacting the service.

```bash
python streamsuturelab.py examples/expected.json --sse examples/city.sse --summary
```

```text
PASS  calls=1  terminal=True  issues=0
```

The replay only reads the capture. It never runs the tool. Save the decompressed SSE body without HTTP headers or transfer framing.

<p align="center"><img src="assets/badges.svg" alt="Python 3.10+ · Dependencies 0 · Version 0.2.1 · Ruff 0.17.8 · License 0BSD" width="635"></p>

[Quick start](#quick-start) · [Integration](#integration) · [Data contract](#data-contract) · [CLI reference](#cli-reference) · [Scope and limits](#scope-and-limits) · [Development and verification](#development-and-verification)

## Why StreamSutureLab?

Both example streams end with `[DONE]`. The broken stream loses the final argument fragments for `read` and `find`. It reaches a terminal state with two invalid argument objects and one mismatch against the expected calls.

- Interleaved deltas are concatenated in arrival order across different calls.
- A stream terminates after dropping the final bytes of a JSON object.
- A Responses final item disagrees with its accumulated deltas.

![Matching index 0 with 2} and index 1 with foo"} restores both argument objects.](assets/concept.svg)

## Quick start

From the repository root, use Python 3.10+ · standard library only.

```bash
python -m pip install .
streamsuturelab examples/safe.json --summary
python -m streamsuturelab examples/safe.json --json
```

To exercise a deliberate failure directly from the checkout, run the next command. Exit `1` is expected. Omit `--summary` for the full JSON report.

```bash
python streamsuturelab.py examples/broken.json --summary
```

![Two JSON streams and one captured response yield exit codes 0, 1 and 0.](assets/demo.svg)

[Passing report](examples/safe-report.json) · [Failing report](examples/broken-report.json) · [Original plot](assets/demo.png). Both controls use synthetic data.

## Integration

Join the decoded chunks, normalize line endings and parse complete SSE data frames. Reconstruct each call by index. For Responses, compare the joined text independently with the argument and item completion events. Finally compare calls in index order against `expected`.

```python
import json
from pathlib import Path
from streamsuturelab import audit

bundle = json.loads(Path("examples/responses-broken.json").read_text(encoding="utf-8"))
report = audit(bundle)
assert report["terminal"] and not report["pass"]
assert "delta_done_mismatch" in {issue["code"] for issue in report["issues"]}
```

Try the [complete Responses stream](examples/responses-safe.json) and the [missing-delta stream](examples/responses-broken.json) with the same command.

After installing the project in CI, add this step. Replace the control with your own input when auditing a real run.

```yaml
- name: Check StreamSutureLab control
  run: python -m streamsuturelab examples/safe.json --summary
```

### Verify arbitrary byte boundaries

```python
import json
from pathlib import Path
from streamsuturelab import audit_bytes

metadata = json.loads(Path("examples/expected.json").read_text(encoding="utf-8"))
with Path("examples/city.sse").open("rb") as capture:
    result = audit_bytes(metadata, iter(lambda: capture.read(1), b""))
assert result["calls"][0]["args"]["city"] == "台北"
```

The decoder accepts a leading UTF-8 BOM, rejects malformed or incomplete characters and buffers at most 16,000,000 input bytes before ordinary frame checks. The limit of 8,000,000 normalized characters still applies. Keep `format` and `expected` in metadata and omit `chunks` in raw mode.

## Data contract

| Field | Contract |
|---|---|
| `format` | `openai` for a single choice at index 0, `responses` for function calls or `anthropic` for tool-use blocks. |
| `chunks` | List of decoded strings. Up to 8,000,000 normalized characters. Include the final blank line. |
| `expected` | Ordered list of calls with `id`, `name` and object-valued `args`. |
| `calls, issues, terminal` | Reconstructed objects, findings by code and index, and whether a terminal event arrived. |

First `issues` record from the failing report

```json
{
  "code": "invalid_arguments",
  "index": 0
}
```

## CLI reference

| Argument | Behavior |
|---|---|
| `bundle` | UTF-8 JSON file up to 16,000,000 bytes. Rejects duplicate keys and nonfinite numbers. |
| `--sse CAPTURE` | Read the event stream from a raw file alongside the metadata JSON. |
| `--summary` | Print a one-line verdict and counts. |
| `--json` | Print the full report. This is the default. |
| `--version` | Show the release version. |
| `-h, --help` | List options and usage. |

| Exit | Meaning |
|---|---|
| `0` | Control passed or the requested help or version was displayed. |
| `1` | A valid run produced findings. |
| `2` | Invalid arguments, data or input file. |

## Scope and limits

Replay is offline and never executes tools. Keep an independent expected call list. These examples cover selected event sequences only. Captured arguments may contain private data.

[OpenAI function calling](https://developers.openai.com/api/docs/guides/function-calling) · [StreamLens](https://github.com/alexandrmotologa/streamlens)

## Development and verification

Use a fresh environment and a clean `dist/` directory. [CI](.github/workflows/ci.yml) covers Python 3.11 and 3.12 on Linux, Windows and macOS.

```bash
python -m pip install build "ruff==0.17.8"
ruff check .
ruff format --check .
python -m build
python tools/check_release.py --install
python -m unittest discover -s tests -v
```

The [release check](tools/check_release.py) runs the installed command from a temporary directory. To regenerate the original plot separately, install `matplotlib` and run `python assets/render_demo.py`. This writes `demo.png` and `fixture-chart.svg` under `assets/`.

[Changelog](CHANGELOG.md) · [GitHub Actions](https://github.com/llwwx/StreamSutureLab/actions/workflows/ci.yml)

## License

[0BSD](LICENSE)
