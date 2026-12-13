# 在 Agent 提交报告前检查整份结果

原表、任务清单、核验字段、交付目标与任务标识由宿主维护。Agent 只能提供候选数组和引用。无需安装工作台即可在应用进程中使用 SDK。

## 第一次接入

在仓库根目录执行以下命令。建议使用独立虚拟环境。核心包只安装 omniagent，不包含网页、PDF、基准或模型。发行名为 omniagent-evidence，导入名为 omniagent。当前通过源码或本地 wheel 安装。

```sh
python -m pip install .
python examples/report_gate.py
```

示例在临时 SQLite 中执行本地记录，程序退出后自动清理。预期草稿通过，随后替换引用得到 CITATION_KEY_MISMATCH，漏掉条目得到 MISSING_ITEM，正确报告得到 RECORDED，重放同一任务得到 REPLAY。

```python
import json
from omniagent import Table, EvidenceVerifier
from omniagent.integrations import make_tool, check_text

source = Table(b"api,build,p95,unit\ncart,v1,80,ms\ncart,v2,80,ms\n", "source.csv")
v = EvidenceVerifier(source, keys=["api","build"], value="p95", unit="unit",
                     expected=[{"api":"cart","build":"v1"}])
candidate = json.dumps([dict(api="cart",build="v1",p95="80",unit="ms",ref="R2")])
feedback = make_tool(v)(candidate)
decision = check_text(v, candidate)
assert not decision["allowed"]
assert decision["code"] == "CITATION_KEY_MISMATCH"
assert decision["output"] is None
```

查看 [报告合同](report-sdk.md) 了解字段、精度和错误码。需要批量找支持记录或人工修正时使用 [audit](batch-api.md)。报告交付只接受明确的引用，不自动采纳建议。即使引用行提供相同值，版本也必须正确。

## 接入 Deep Agents 与 LangGraph

如需复跑已测试的框架路径，在独立环境执行 `python -m pip install ".[agents]"`。将以下调用放进宿主，复用上面的 v。model 为原有工具调用模型，job_id 是持久、唯一的宿主任务标识，target_db 是宿主管理的 SQLite 文件。实际模型可能产生调用费用。仅复现实验可使用后面的脚本模型流程。

```python
from deepagents import create_deep_agent
from omniagent.integrations import make_tool, make_gate

def submit(model, user_request, job_id, target_db):
    agent = create_deep_agent(model=model, tools=[make_tool(v)],
                              system_prompt="Return only a JSON array of records with api, build, p95, unit, ref. All values must be strings.")
    response = agent.invoke({"messages":[{"role":"user", "content":user_request}]})
    final_text = response["messages"][-1].content
    gate = make_gate(v, target_db, job_id)
    return gate.invoke({"text": final_text})
```

- 工具只提供反馈。不要把工具调用成功、初稿通过或自动匹配到的支持行当成最终报告已经通过。
- 宿主只取最终字符串调用门控。非字符串、Markdown 围栏、重复 JSON 键以及非数组内容无法通过。需要内容块转换时，请由宿主定义无歧义的提取规则。不要直接发布模型事件、流式草稿或未经检查的文件。
- 只有 RECORDED 携带已核验的输出。REVIEW 表示本次不写入。相同 job_id 再提交相同来源摘要和相同行序、字符串内容时返回 REPLAY；不同内容或来源得到 JOB_CONFLICT。两者均无新输出。更换预期规则或任务必须分配新的任务标识。
- 模型或存储故障应保留失败状态，调用方不能将异常当作通过。本地账本只保证单个数据库内按 job_id 唯一，不能保证外部邮件、网络请求或文件交付只发生一次。生产系统还需要自己的重试、去重和审计机制。
- 适配器不约束 Agent 可能另行调用的工具。若需强制核验，请把所有实际交付权限留在使用最终结果的宿主中。

## 可复现实验

从源码根目录执行。输出目录必须不存在，以保留上次结果。框架版本由 agents 额外依赖声明，脚本只让测试替身返回预置响应，真实执行工具调用和图分支，不访问在线推理模型。

```sh
python -m bench.report_cases cases.json
python -m bench.run_reports --cases cases.json --out runs/direct
python -m bench.run_reports --cases cases.json --out runs/framework --framework
python -m bench.time_reports runs/timing.json
```

冻结输入 SHA-256 为 `bd93cd5668485dd4f795bd8946b732f003e432137d45c344e13011616a1144d4`。两个场景各 24 份报告，每份预期两项。计入正例、同值错组、值或单位错误、缺失、冲突、交付流程变化。中断重试模拟首次提交回执丢失后重建图，不模拟断电。打开 Studio 的“轨迹复核”可查看 [48 条实际框架输出](../studio/static/traces.jsonl)。

| 受控判定方式 | 误放行 / 38 | 误拒绝 / 10 |
|---|---:|---:|
| 直接接受候选 | 38 | 0 |
| 采用最后一次工具结果，未调用则拒绝 | 2 | 2 |
| 业务强规则，完整清单与精确连接 | 0 | 0 |
| SDK 整份复核 | 0 | 0 |
| Deep Agents 调用后由 LangGraph 复核 | 0 | 0 |

该对照使用固定候选，隔离工具调用与最终提交改变的影响。普通严格规则同样判对这些已知输入，不据此声称减少自然模型错误。时间实验只针对全部通过的规范数字，预热三轮后轮换顺序测量三十轮。第二个强规则变体增加双向单元格定位和答案摘要，未实现通用错误解释和所有类型检查。SDK 额外进行输入复制、格式检查及证据构造。请在实际工作负载重测。
