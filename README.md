# OmniAgent · Evidence Verification for AI Agents

**Catch wrong citations before your AI agent ships a report.**

[Live demo](https://longevitywxz.github.io/OmniAgent/) · [Quick start](#quick-start) · [Documentation](docs/studio-guide.md) · [Examples](studio/static/templates.json) · [Python SDK](docs/report-sdk.md) · [Integrations](docs/connectors.md) · [中文](README.zh-CN.md)

[![Same accuracy, different version](docs/cover.png)](https://longevitywxz.github.io/OmniAgent/)

## Same number. Wrong evidence.

An agent reports **91% for Model A v1** and cites R2. Both rows have the same score. Which row supports the claim?

| Source | Model | Version | Accuracy |
|---|---|---|---:|
| R1 | Model A | v1 | 91% |
| R2 | Model A | v2 | 91% |

```diff
  Accuracy   91% = 91%
- Cited      v2  [R2]
+ Required   v1  [R1]
```

[Try the correction](https://longevitywxz.github.io/OmniAgent/) on the sample page, or [download the standalone HTML](https://raw.githubusercontent.com/longevitywxz/OmniAgent/main/docs/index.html) and open it locally. The demo uses built-in records only. Studio handles your files on your machine.

## Why OmniAgent?

Check a claim against the right object, build, dataset and unit. Inspect the original row, compare conflicting evidence and keep a record of manual corrections. In an agent workflow, freeze the source and required items outside the model, then verify the **actual final report**. A draft can pass before its citation changes.

## Quick start

### For users

Use Python 3.11+ in a virtual environment. Studio currently has a Chinese interface.

```sh
git clone https://github.com/longevitywxz/OmniAgent.git
cd OmniAgent
python -m pip install ".[studio]"
python -m studio --open
```

Choose **导入文件**, select a source and paste a report. Review the proposed fields, then select **提取声明并核验**. Click any claim to inspect the evidence. Save the HTML report or export JSON. [Windows launcher](docs/启动说明.md) · [Local data and limits](docs/studio-guide.md).

### For developers

From the checkout, run `python -m pip install .` and `python examples/report_gate.py`. The core wheel works without Studio or API keys.

```python
from omniagent import EvidenceVerifier, Table

source = Table(b"model,version,accuracy\nA,v1,91\nA,v2,91\n", "results.csv")
gate = EvidenceVerifier(source, keys=["model", "version"], value="accuracy",
                        unit=None, expected=[{"model": "A", "version": "v1"}])
decision = gate.verify([{"model":"A","version":"v1","accuracy":"91","ref":"R2"}])
assert decision["code"] == "CITATION_KEY_MISMATCH"
assert decision["output"] is None
```

Only send the returned output after `allowed` is true. Keep the publishing channel under host control. [Final-report example](examples/report_gate.py) · [MCP, REST and CI](docs/connectors.md).

## Use cases and features

| Task | Workflow |
|---|---|
| Model evaluations and software latency | Match versions, datasets, environments and metrics in [six guided cases](studio/static/templates.json) |
| AI analysis and finance reports | Read workbook sheets and text, edit candidate claims, compare project versions and export evidence |
| GitHub benchmarks | Check structured README tables in [CI](action.yml) with source-row suggestions |
| Two tables | Review column mappings, filter anomalies and correct references in [batch mode](docs/workflows.md) |
| Scientific evidence | Locate a [published example](docs/research-cli.md) and inspect the paper and supplement in the [PDF reader](docs/演示指南.md) |

[![Batch verification and correction](docs/replay.gif)](docs/workflows.md)

## Integrations

| Path | Status | Guide |
|---|---|---|
| Python, Studio, CLI | 🟢 Local implementation | [SDK](docs/report-sdk.md) · [Studio](docs/studio-guide.md) |
| Deep Agents, LangGraph | 🟢 Scripted model, real framework execution | [Reproduction](docs/host-integration.md) |
| MCP stdio, REST, OpenAPI | 🟢 Tool and HTTP tests | [Host policy](connectors/host-policy.json) |
| OpenAI Agents, AutoGen, AG2, LlamaIndex | 🟢 Offline SDK tool calls | [Adapters](connectors/sdk_tools.py) |
| Dify | 🟡 Local plugin tool, no hosted deployment | [Plugin](connectors/dify) |
| CrewAI, LangChain | 🟢 Offline SDK tool calls | [Setup and scope](docs/connectors.md) |
| GitHub Actions | [![Evidence checks](https://github.com/longevitywxz/OmniAgent/actions/workflows/evidence.yml/badge.svg)](https://github.com/longevitywxz/OmniAgent/actions/workflows/evidence.yml) | [Workflow](.github/workflows/evidence.yml) |
| Codex, Claude, Cursor, VS Code, low-code tools | 🟡 Client configurations and workflows | [Platform matrix](docs/connectors.md) |

## How it works and limitations

Extraction proposes editable fields. Deterministic checks compare those fields against selected rows. Explicit citations and support searches are shown separately. The host can additionally require complete, unique coverage of an expected list. [Report contract](docs/report-sdk.md) · [Audit API](docs/batch-api.md).

In **48 constructed reports**, relying on the last tool decision admitted two wrong submissions and rejected two correct ones. A strict handwritten join with coverage checks, the SDK and the final framework check each made zero decision errors. The strict join was faster. At 2,000 valid records, one local run measured 15.21 ms median for that join and 82.51 ms for the SDK. [Reproduce the comparison](docs/host-integration.md). These controlled inputs cannot establish natural hallucination rates or developer time savings.

[27 data examples and licenses](docs/scenarios.md) · [Scientific CLI and replay](docs/research-cli.md) · [Historical evaluations](docs/verification.md) · [Release notes](CHANGELOG.md).

## FAQ

1. **What is OmniAgent?** A local evidence checker and Python component for structured claims.
2. **Does it plan and execute tasks?** Your agent retains planning and execution.
3. **Do I need a key?** Core verification and local rules require none.
4. **Where does data go?** Local Studio uses loopback and browser storage. Optional model calls, exports and external hosts have their own data boundaries.
5. **Why use it alongside SQL or Pandas?** A strict join can be enough. The SDK packages coverage, conflict handling, citation checks and explanations.
6. **How does it relate to Guardrails?** Use it where validation requires a specific source record and a host-owned scope.
7. **Can it verify every sentence?** It checks extracted fields. Inspect skipped passages and the original wording.
8. **What if citations are missing?** A search can find support. The final verifier requires explicit valid references.
9. **Can it read PDFs automatically?** Text, selected tables and optional OCR yield candidates. Confirm the source and units.
10. **Can I keep my agent?** Yes. Register a tool and enforce an independent check at submission.
11. **Does this prevent every hallucination?** No. Source truth, omissions outside the expected scope and arbitrary reasoning remain open.
12. **Before deployment?** Validate the mapping and trusted sources. Review [limits and data retention](docs/studio-guide.md). Local services assume a single operator.

## Roadmap and contributing

Open validation questions include onboarding time, independent user testing and real deployment error rates. Please include a minimal redistributable example, expected decision and regression test when contributing. Run `python -m unittest discover -v`.

[Apache-2.0](LICENSE) covers code and original materials. Publications and third-party datasets retain their respective terms. Paper PDFs are excluded.
