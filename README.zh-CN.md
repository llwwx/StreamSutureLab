<h1 align="center">StreamSutureLab</h1>

<p align="center"><strong>SSE 结束后，逐个核对工具收到的参数。</strong></p>

<p align="center"><a href="README.md">English</a> · <strong>简体中文</strong> · <a href="examples/">示例</a> · <a href="tests/">测试</a></p>

<p align="center"><img src="assets/banner.zh-CN.svg" alt="read 和 find 两次调用的尾部片段逆序到达。" width="960"></p>

**一分钟回放原始响应** · 本地响应里有一次查询“台北”的 `lookup` 调用。无需连接服务，用 UTF-8 正文核对[预期调用](examples/expected.json)。

```bash
python streamsuturelab.py examples/expected.json --sse examples/city.sse --summary
```

```text
PASS  calls=1  terminal=True  issues=0
```

回放只读取文件，不执行工具。请保存解压后的 SSE 正文，去除 HTTP 头与传输层分块标记。

<p align="center"><img src="assets/badges.zh-CN.svg" alt="Python 3.10+ · 运行依赖 0 · 版本 0.2.1 · Ruff 0.17.8 · 许可 0BSD" width="531"></p>

[快速开始](#快速开始) · [集成方式](#集成方式) · [输入与输出](#输入与输出) · [命令行参考](#命令行参考) · [适用范围与限制](#适用范围与限制) · [开发与验证](#开发与验证)

## 为什么使用 StreamSutureLab

正反例都收到了 `[DONE]`，反例却丢失了 `read` 和 `find` 各自的参数尾片。流已终止，仍留下两个参数错误和一个预期调用不匹配。

- 把不同调用的交错增量按到达顺序拼在一起。
- 参数 JSON 丢失尾部后，流仍正常结束。
- Responses 的最终条目与累积增量不一致。

![把尾部片段按索引 0 和 1 分配，分别还原 read 与 find 的参数。](assets/concept.zh-CN.svg)

## 快速开始

在仓库根目录运行，使用 Python 3.10+ · 仅需标准库。

```bash
python -m pip install .
streamsuturelab examples/safe.json --summary
python -m streamsuturelab examples/safe.json --json
```

下面直接运行源码中的反例，预期退出码为 `1`。去掉 `--summary` 即可获得完整 JSON 报告。

```bash
python streamsuturelab.py examples/broken.json --summary
```

![两份 JSON 流和一份响应正文依次返回 0、1 和 0。](assets/demo.zh-CN.svg)

[通过报告](examples/safe-report.json) · [失败报告](examples/broken-report.json) · [原始图表](assets/demo.png)。对照案例使用合成数据。

## 集成方式

先拼接解码后的分块，统一换行并解析完整的 SSE 数据帧。按索引重建每次调用。对 Responses 分别核对参数完成事件和条目完成事件，最后按索引顺序与 `expected` 对比。

```python
import json
from pathlib import Path
from streamsuturelab import audit

bundle = json.loads(Path("examples/responses-broken.json").read_text(encoding="utf-8"))
report = audit(bundle)
assert report["terminal"] and not report["pass"]
assert "delta_done_mismatch" in {issue["code"] for issue in report["issues"]}
```

同一命令还可以检查 [完整 Responses 流](examples/responses-safe.json) 与 [缺失增量的流](examples/responses-broken.json)。

在 CI 安装项目后加入下列步骤。接入实际任务时，请改用自己的输入。

```yaml
- name: Check StreamSutureLab control
  run: python -m streamsuturelab examples/safe.json --summary
```

### 验证任意字节分块

```python
import json
from pathlib import Path
from streamsuturelab import audit_bytes

metadata = json.loads(Path("examples/expected.json").read_text(encoding="utf-8"))
with Path("examples/city.sse").open("rb") as capture:
    result = audit_bytes(metadata, iter(lambda: capture.read(1), b""))
assert result["calls"][0]["args"]["city"] == "台北"
```

解码器接受开头的 UTF-8 BOM，拒绝无效或截断的字符，最多接收 16,000,000 字节后进行常规帧检查。换行归一化后的 8,000,000 字符上限仍然有效。直接读取原始字节时，元数据中保留 `format` 和 `expected`，省略 `chunks`。

## 输入与输出

| 字段 | 约束与含义 |
|---|---|
| `format` | `openai` 支持索引为 0 的单个选项，`responses` 支持函数调用，`anthropic` 支持工具使用块。 |
| `chunks` | 已解码的字符串列表，统一换行后最多 8,000,000 个字符，末尾保留空行。 |
| `expected` | 有序调用列表，每项有 `id`、`name` 与对象类型的 `args`。 |
| `calls, issues, terminal` | 重建结果、含问题代码与调用索引的记录、是否收到终止事件。 |

失败报告中 `issues` 的第一项

```json
{
  "code": "invalid_arguments",
  "index": 0
}
```

## 命令行参考

| 参数 | 作用 |
|---|---|
| `bundle` | UTF-8 JSON 文件，最多 16,000,000 字节，拒绝重复键和非有限数。 |
| `--sse CAPTURE` | 将原始事件流文件与元数据 JSON 配合使用。 |
| `--summary` | 输出一行结论和统计量。 |
| `--json` | 输出完整报告，默认采用此格式。 |
| `--version` | 显示版本号。 |
| `-h, --help` | 查看参数和用法。 |

| 退出码 | 含义 |
|---|---|
| `0` | 检查通过，或成功显示帮助、版本。 |
| `1` | 运行完成并发现问题。 |
| `2` | 参数、数据或输入文件无效。 |

## 适用范围与限制

仅离线回放，不执行工具。请独立保存预期调用列表。示例只覆盖特定事件序列。捕获的参数可能含有隐私数据。

[OpenAI function calling](https://developers.openai.com/api/docs/guides/function-calling) · [StreamLens](https://github.com/alexandrmotologa/streamlens)

## 开发与验证

请在独立环境中运行，并确保 `dist/` 为空。[CI](.github/workflows/ci.yml) 覆盖 Linux、Windows 和 macOS 上的 Python 3.11、3.12。

```bash
python -m pip install build "ruff==0.17.8"
ruff check .
ruff format --check .
python -m build
python tools/check_release.py --install
python -m unittest discover -s tests -v
```

[发布检查](tools/check_release.py) 会在临时目录中调用安装后的命令。若要单独重新生成原始图表，安装 `matplotlib` 后运行 `python assets/render_demo.py`，结果为 `assets/` 下的 `demo.png` 与 `fixture-chart.svg`。

[变更记录](CHANGELOG.md) · [GitHub Actions](https://github.com/llwwx/StreamSutureLab/actions/workflows/ci.yml)

## 许可证

[0BSD](LICENSE)
