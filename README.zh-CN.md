# OmniAgent · AI 报告与智能体证据核验

**在 AI 提交报告之前，找出错误引用。** [免安装演示](https://longevitywxz.github.io/OmniAgent/) · [English](README.md) · [操作手册](docs/studio-guide.md) · [集成矩阵](docs/connectors.md)

[![同样是 91%，引用对了吗？](docs/cover.png)](https://longevitywxz.github.io/OmniAgent/)

Model A 的 v1 和 v2 准确率都是 91%。报告写 v1，却引用 v2 的 R2。核验器会指出版本条件错误，等待你确认 R1。在线演示只用固定样例，不接收文件。

## 普通用户

安装 Python 3.11+，在虚拟环境运行以下命令。Windows 安装依赖后也可以双击 [启动工作台.cmd](启动工作台.cmd)。

```sh
git clone https://github.com/longevitywxz/OmniAgent.git
cd OmniAgent
python -m pip install ".[studio]"
python -m studio --open
```

从「核验」导入 Excel 和 Word，确认字段，检查候选和未识别片段。选择声明对照原始行，确认修正后导出。有两张表时使用[批量核验](docs/workflows.md)。科研证据可进入 [PDF 工作区](docs/演示指南.md)。

## 开发者

在源码目录执行 `python -m pip install .` 和 `python examples/report_gate.py`。宿主锁定来源、任务清单与输出通道，核验即将交付的完整结构化报告。可选运行 `python -m pip install ".[mcp]"`，然后按[接入说明](docs/connectors.md)启动。 [Python SDK](docs/report-sdk.md) · [框架复现](docs/host-integration.md) · [科研命令行](docs/research-cli.md)

## 适用范围

工作台提供六个完整构造任务、[27 个跨领域样本](docs/scenarios.md)、版本对照、异常复核和报告导出。48 份受控报告中，沿用工具上次判断会误放 2 份、误拒 2 份。手写严格关联检查、SDK 和框架最终复核均无误判，手写规则更快。仍需独立用户和真实业务数据评估接入成本及自然错误率。

请阅读[常见问题](README.md#faq)、[本地数据与限制](docs/studio-guide.md)和[版本记录](CHANGELOG.md)。欢迎提交可公开复现的反例和回归测试。代码采用 [Apache-2.0](LICENSE)，第三方材料保留原许可。
