<h1 align="center">OmniAgent Studio</h1>

<p align="center"><strong>核对 AI 答案和原始记录，找出引用错的对象、版本与条件</strong></p>

<p align="center">
  <a href="#quick-start"><img alt="本地体验 · 快速启动" src="https://img.shields.io/badge/本地体验-快速启动-176ddd?style=for-the-badge"></a>
  <a href="docs/workflows.md"><img alt="两张表 · 批量核验" src="https://img.shields.io/badge/两张表-批量核验-6554d9?style=for-the-badge"></a>
  <a href="docs/演示指南.md"><img alt="PDF · 原文摘录" src="https://img.shields.io/badge/PDF-原文摘录-087f75?style=for-the-badge"></a>
  <a href="docs/scenarios.md"><img alt="示例 · 27 项" src="https://img.shields.io/badge/示例-27_项-b96912?style=for-the-badge"></a>
  <a href="LICENSE"><img alt="Code Apache 2.0" src="https://img.shields.io/badge/Code-Apache_2.0-7341bb?style=for-the-badge"></a>
</p>

[![两个版本的准确率都是 91%，怎样发现错误引用？](docs/cover.png)](#quick-start)

[复现 91% 错引](docs/workflows.md#先试一次版本错引)　·　[核验自己的两张表](docs/workflows.md#原始记录和答案分别在两张表里)

**Model A v1 和 v2 在测试集上都是 91%。** 如果一份报告声称 v1 得到 91%，却引用 v2 的记录，只查数值就会漏掉这个错误。打开“找出错引”，检查版本差异，再换回支持原答案的记录。

- [开始使用](#quick-start) · [两张表自动匹配、筛选异常、恢复工作区](docs/workflows.md)
- [27 个场景及数据来源](docs/scenarios.md) · [PDF 原文核验](docs/演示指南.md)
- [安装独立 SDK](docs/report-sdk.md) · [接入 Deep Agents / LangGraph](docs/host-integration.md) · [可运行的提交示例](examples/report_gate.py)
- [Python 批量接口](docs/batch-api.md) · [可运行示例](examples/batch_demo.py) · [科研核心](docs/API.md)

## Quick start

Verify the evidence behind a claim. Match objects, versions and conditions before comparing a value. Studio 0.5.0 runs on your machine. The table tools require Python 3.11+ and the standard library.

```sh
git clone https://github.com/longevitywxz/OmniAgent.git
cd OmniAgent
python -m studio --open
```

Use **找出错引** for the version example or **批量核验** to check a table of claims against a separate source. Explicit references are checked before any replacement. A suggested correction needs your confirmation. Without a reference column, matching looks for supporting rows and cannot verify an original citation.

![Recorded interaction showing the wrong version, corrected source and both decisions](docs/replay.gif)

## Embed the report verifier

Install the library from this checkout. The wheel has no runtime dependencies and does not include Studio. The following example runs entirely locally.

```sh
python -m pip install .
python examples/report_gate.py
```

Keep the source, required records and output channel under host control. Recheck the **actual final report** even if an agent already checked its draft.

```python
from omniagent import EvidenceVerifier, Table

source = Table(b"api,build,p95,unit\ncart,v1,80,ms\ncart,v2,80,ms\n", "metrics.csv")
verifier = EvidenceVerifier(source, keys=["api", "build"], value="p95", unit="unit",
                            expected=[{"api": "cart", "build": "v1"}])
result = verifier.verify([{"api":"cart", "build":"v1", "p95":"80", "unit":"ms", "ref":"R2"}])
assert not result["allowed"] and result["output"] is None
assert result["code"] == "CITATION_KEY_MISMATCH"
```

[Connect a tool and a final check to Deep Agents and LangGraph](docs/host-integration.md). Studio's **轨迹复核** view replays 48 controlled reports. The framework executes real tool calls and routing with scripted chat responses. In these fixtures, using only the most recent tool verdict accepted two wrong submissions and rejected two valid ones. The strict reference join and the SDK both made zero decision errors. The exercise measures routing behavior, not natural model accuracy.

## Use the batch checker in Python

```python
from omniagent import Table, audit

source = Table(b"model,version,accuracy\nA,v1,91\nA,v2,91\n", "source.csv")
claims = Table(b"model,version,accuracy,ref\nA,v1,91,R2\n", "answers.csv")
item = audit(source, claims, keys=[[0, 0], [1, 1]], value=[2, 2], citation=3)["rows"][0]
assert item["code"] == "CITATION_KEY_MISMATCH"
assert item["suggestion"] == 0  # R1 in Studio
```

Run `python -m examples.batch_demo` for a full example. The caller chooses the relevant fields and supplies trusted snapshots. The checks do not independently establish the truth of the source or infer omitted business rules.

## Optional PDF workspace

**本地工作台**　Windows 安装下方 PDF 依赖后，完整解压项目并双击 [启动工作台.cmd](启动工作台.cmd)。查看[三分钟演示与操作说明](docs/演示指南.md)及[开发实验记录](docs/实验记录-工作台.md)。

To try the PDF workspace in an isolated Python environment, install the optional dependencies, fetch the example paper and supplement once, then start the local app. Skip the download to work only with your own files.

```sh
python -m pip install -r studio/requirements.txt
python -m studio.samples
python -m studio --open
```

Click **原文摘录** to open the reader. The example opens with two human-reviewed rows. Importing a PDF instead uses a rule-based candidate extractor. Inspect the highlighted cells, correct fields, confirm the experiment binding and run the same validation core. Uploaded files stay in memory on this machine.

## What the scientific validator checks

The same material can appear in several experiments. A model can cite a real measurement and a real condition yet attach the measurement to the wrong experiment. OmniAgent checks their relationship before accepting a structured answer.

In [Kutorglo et al., Table 4 and §2.5](https://pmc.ncbi.nlm.nih.gov/articles/PMC10414019/), two entries for the same material report different hydrogen evolution rates.

| Table 4 | Added Pt | Sacrificial agent | Rate (μmol g⁻¹ h⁻¹) |
|---|---|---|---:|
| Entry 1 | No | None | 28 |
| Entry 3 | No | Ethanol | 335 |

Ask for the rate without an added sacrificial agent. The [correct submission](examples/real_conditions/correct.json) returns `COMPLETE` with **28**. The [mixed submission](examples/real_conditions/misjoined.json) cites the wrong row and returns `INCOMPLETE`. Changing the answer after selecting valid evidence produces `OUTPUT_MISMATCH`.

The [source records](examples/real_conditions/sources/table4.json) were transcribed by hand. The mismatches are constructed tests. The host supplies the experiment assignments, the trusted task and the source snapshots. The optional workspace can extract unconfirmed candidates from selected table layouts. No live model error rate was measured.

## Scientific CLI examples

```sh
git clone https://github.com/longevitywxz/OmniAgent.git
cd OmniAgent
python scripts/smoke_release.py
```

```text
correct COMPLETE
misjoined INCOMPLETE
supplement F COMPLETE calls 1 cost 1
supplement D INCOMPLETE calls 1 cost 1
```

Inspect a decision with its evidence locations, values and units.

```sh
python -m omniagent check examples/real_conditions/correct.json --sources examples/real_conditions/sources --task examples/real_conditions/host-task.json
```

Replay a one-call follow-up using public hints about missing fields. Pick a new trace path for each run.

```sh
python -m omniagent run examples/offline/episode.json --sources examples/offline/sources --tools examples/offline/host-tools.json --task examples/offline/host-task.json --policy F --trace demo.jsonl
```

## Use it in a pipeline

```python
from pathlib import Path
from omniagent.contracts import loads
from omniagent.evaluate import check_untrusted
from omniagent.host import read_sources

base = Path("examples/real_conditions")
task = loads((base / "host-task.json").read_text(encoding="utf-8"))
sources = read_sources(base / "sources")
candidate = loads((base / "correct.json").read_text(encoding="utf-8"))
decision = check_untrusted(candidate, sources, expected_task=task)
print(decision.status, decision.claims)
```

Keep the task, source files and tool responses under host control. A candidate cannot supply its own receipts or relax the frozen task. Each accepted field must resolve to the same paper, revision, sample and experiment. Missing values stay unknown. Conflicting evidence may require review. Use ordinary decimal strings for fractional rates, such as `"0.028"`.

| Exit | State | Meaning |
|---:|---|---|
| 0 | COMPLETE | The submitted or reconstructed answer has joint support |
| 1 | INCOMPLETE | No eligible group has adequate support |
| 2 | REVIEW | A relevant conflict requires review |
| 3 | INVALID_INPUT | The input violates the contract |
| 4 | ERROR | The run failed |
| 5 | OUTPUT_MISMATCH | The proposed answer or its citations differ from replay |
| 6 | NOT_APPLICABLE | The full-read baseline cannot run under this budget |

## Reproduce the evaluation

```sh
python -m unittest discover -v
python -m bench.run --split dev --offline
```

The scorer checks the selected experiment, submitted values, detailed citations and actions against the frozen fixtures and the evidence actually opened. It is independent of the production validator. The [35 aggregate rows](docs/results.csv) cover **24 synthetic cases × 7 policies × 5 budgets**. At three calls, all six strict policies recovered the same six recoverable cases. The fixed-order policy also reached that ceiling. [Results, denominators and limitations](docs/verification.md)

## 中文说明

工作台支持跨领域表格与人工 PDF 摘录。科研命令行核心检查数值、条件和引用能否共同指向同一次实验，支持一个样品下的单组存在性查询，字段包括产氢速率、光源和是否外加牺牲剂。上面的命令可以在离线环境复现跨组误拼、答案篡改和有限预算补查。

接入时由宿主锁定任务并提供可信结构化来源。实验归属需要事先确认，校验器无法替代原文标注。命令行策略评测使用合成开发题。另有真实 PDF 开发测试与表格的受控反例，三者分开报告。

- [接口、数据格式和数值精度](docs/API.md)
- [补查策略、执行轨迹与独立评分](docs/RUNNER.md)
- [验证结果与适用范围](docs/verification.md)

## Contributing

To report a mismatch, include a minimal shareable task, source records, the candidate and the expected decision. Use synthetic examples when source material cannot be redistributed. Run the tests and include a regression case with a fix.

## License

The code and original project materials are available under the [Apache License 2.0](LICENSE). Referenced publications retain their original terms. The repository does not redistribute paper PDFs. The [seven public table excerpts](docs/scenarios.md#sources) retain their respective terms.
