# StreamSutureLab

![Actual positive/negative fixture demo](assets/demo.png)

**Verify streamed tool-call reconstruction against an expected final call set.**

## Why
An inference stream can render text correctly while tool JSON fragments are lost, interleaved or assigned to the wrong tool. Reassemble captured server-sent-event text chunks and check at the protocol boundary before execution.

```sh
python streamsuturelab.py examples/safe.json
python streamsuturelab.py examples/broken.json
```
Fields: format=openai, anthropic or responses, chunks=list of decoded transport text fragments, expected=list of {id,name,args} objects. OpenAI supports one choice (index 0) and synchronous function tool deltas by index; Anthropic supports client tool_use blocks and input_json_delta. Requires terminal event and complete blocks; reports reconstructed arguments and mismatches. No tool execution, no request forwarding, no model API. Does not detect every unobserved loss without a separately captured expected call set; HTTP transport and UTF-8 decoding occur upstream. Related [OpenAI function calling](https://developers.openai.com/api/docs/guides/function-calling) and [StreamLens](https://github.com/alexandrmotologa/streamlens).

中文：把真实捕获的 SSE 内容分片导入，按调用索引重组参数，检测遗漏尾帧、调用 ID 串线和最终 JSON 不一致。故意删除分片的反例可以直接复现。

## Development

Run `python -m unittest discover -s tests -v` from this directory. Install from this checkout with `python -m pip install .` to use `streamsuturelab`. Not a published registry package. License: 0BSD.

## Release example

Actual CLI output is saved in `examples/safe-report.json` and `examples/broken-report.json`. The demos deliberately exercise positive and negative cases; these are synthetic fixtures, not performance benchmarks. Both exit codes are tested.

GitHub Actions builds the sdist and wheel on Linux, macOS and Windows (Python 3.11/3.12), installs the wheel and verifies the console entry point outside the source tree. Hosted CI has not run yet. For a local release check, use a fresh virtual environment: install `build`, run `python -m build`, then `python tools/check_release.py --install` and the tests from the repository root.

## v0.2.0 improvements

Adds OpenAI Responses function-call fixtures and offline reconstruction. Compares the joined deltas to both arguments.done and output_item.done, and checks identity/terminal sequencing. `python streamsuturelab.py examples/responses-safe.json`. 依据 [OpenAI function-calling stream](https://developers.openai.com/api/docs/guides/function-calling) 的公开事件结构，非生产流实测。

### Regenerate the demonstration graphic

`python -m pip install matplotlib` then `python assets/render_demo.py`. The included PNG and editable SVG come from the saved local fixture reports, not invented benchmarks.
