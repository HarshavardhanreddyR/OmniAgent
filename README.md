# OmniAgent

**Check whether a scientific answer is supported by one experiment.**

Python 3.11+ · Standard-library core · Optional PDF workspace · [Apache-2.0](LICENSE) · [中文说明](#中文说明)

## Local document workspace

**本地工作台**　Windows 完整解压后双击 [启动工作台.cmd](启动工作台.cmd)。查看[三分钟演示与操作说明](docs/演示指南.md)及[开发实验记录](docs/实验记录-工作台.md)。

To try the PDF workspace in an isolated Python environment, install the optional dependencies, fetch the example paper and supplement once, then start the local app. Skip the download to work only with your own files.

```sh
python -m pip install -r studio/requirements.txt
python -m studio.samples
python -m studio --open
```

The example opens with two human-reviewed rows. Importing a PDF instead uses a rule-based candidate extractor. Inspect the highlighted cells, correct fields, confirm the experiment binding and run the same validation core. Uploaded files stay in memory on this machine.

## What the validator checks

The same material can appear in several experiments. A model can cite a real measurement and a real condition yet attach the measurement to the wrong experiment. OmniAgent checks their relationship before accepting a structured answer.

In [Kutorglo et al., Table 4 and §2.5](https://pmc.ncbi.nlm.nih.gov/articles/PMC10414019/), two entries for the same material report different hydrogen evolution rates.

| Table 4 | Added Pt | Sacrificial agent | Rate (μmol g⁻¹ h⁻¹) |
|---|---|---|---:|
| Entry 1 | No | None | 28 |
| Entry 3 | No | Ethanol | 335 |

Ask for the rate without an added sacrificial agent. The [correct submission](examples/real_conditions/correct.json) returns `COMPLETE` with **28**. The [mixed submission](examples/real_conditions/misjoined.json) cites the wrong row and returns `INCOMPLETE`. Changing the answer after selecting valid evidence produces `OUTPUT_MISMATCH`.

The [source records](examples/real_conditions/sources/table4.json) were transcribed by hand. The mismatches are constructed tests. The host supplies the experiment assignments, the trusted task and the source snapshots. The optional workspace can extract unconfirmed candidates from selected table layouts. No live model error rate was measured.

## Run in a minute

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

OmniAgent 检查科研助手提交的数值、条件和引用能否共同指向同一次实验。当前版本支持一个样品下的单组存在性查询，字段包括产氢速率、光源和是否外加牺牲剂。上面的命令可以在离线环境复现跨组误拼、答案篡改和有限预算补查。

接入时由宿主锁定任务并提供可信结构化来源。实验归属需要事先确认，校验器无法替代原文标注。评测使用合成开发题，真实论文只用于人工转录示例。

- [接口、数据格式和数值精度](docs/API.md)
- [补查策略、执行轨迹与独立评分](docs/RUNNER.md)
- [验证结果与适用范围](docs/verification.md)

## Contributing

To report a mismatch, include a minimal shareable task, source records, the candidate and the expected decision. Use synthetic examples when source material cannot be redistributed. Run the tests and include a regression case with a fix.

## License

The code and original project materials are available under the [Apache License 2.0](LICENSE). Referenced publications retain their original terms. The repository includes manually transcribed facts and source links, with no paper PDFs.
