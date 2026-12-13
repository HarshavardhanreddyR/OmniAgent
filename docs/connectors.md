# OmniAgent 0.6.0 开发者接入

本章覆盖体验评审第六、七章的21种平台路径。核心核验仍为标准库；所有适配器都调用现有Table／audit／EvidenceVerifier，不调用模型。`verify_report`只使用服务启动时宿主冻结的来源、字段及expected；候选请求不能更改它们。工具预览不能代替宿主对实际最终输出的再次核验。

## 快速运行与依赖

从仓库根目录运行，或先在自己的虚拟环境安装本项目。Python 3.11+；Dify插件运行时使用Python 3.12。

```text
python -B -m omniagent.bridge_cli check --source connectors/results.csv --claims connectors/README.md --keys model:model,version:version --value accuracy:accuracy --citation ref --format github
python -B -m omniagent.bridge_rest --config connectors/host-policy.json --port 8787
python -B -m omniagent.bridge_mcp --config connectors/host-policy.json
```

CLI与REST不需要额外依赖。MCP需在调用解释器环境安装`mcp>=1.26,<2`，使用官方Python SDK的stdio服务和客户端。参考[官方stdio协议](https://modelcontextprotocol.io/specification/2025-06-18/basic/transports)；固定v1范围以免误用主分支已变更的v2接口。stdio标准输出只写协议消息。

`connectors/host-policy.json`为宿主配置样例：source是`{name,text,table?}`，其余为keys字段名列表、value字段名、unit字段名或null、expected身份字典列表及可选citation字段名。管理员应自行准备、审核并固定配置；模型请求不能提交替代策略。没有--config时探索工具仍可用，verify_report明确报HOST_POLICY_REQUIRED。

## 六个MCP工具与共享调用契约

每个工具均接收单个`request`对象。可以通过`python -B -m omniagent.bridge_cli call TOOL --request request.json --config host-policy.json`离线调用同一调度；实际工具JSON Schema由`omniagent.bridge_schema.schemas()`提供。

| 工具 | request内容 | 输出与边界 |
| --- | --- | --- |
| verify_claim | source、record、keys字段名列表、value字段名；可选unit、citation | 单条EvidenceVerifier预览，scope=single_claim_preview；此处任务取自当前查询，不是最终交付门禁。record需含全部字段和引用。 |
| verify_report | 只有records列表 | 宿主启动策略下的整份报告结果；不能指定来源、字段、expected或override。 |
| find_evidence | source、record、keys、value，可选unit | record只含键、值及所选单位，不含ref；精确匹配，返回found、有效suggestion及audit。不做模糊或跨版本搜索。 |
| compare_tables | source、claims、keys列索引对列表、value列索引对，可选unit、citation、overrides | 两表audit完整结果，加原文件sha、物理行号及allowed；列索引0基。 |
| explain_mismatch | audit对象 | 对已提供的audit解释，不重新验证其真实性。 |
| export_audit_report | audit对象，可选format=json/csv/markdown | 返回content及mime；只生成离线内容，不写文件、不发送消息。 |

source／claims输入均为`{name:str,text:str,table?:int}`，不接受任意文件路径或URL。CSV／TSV及结构化Markdown表内置支持，最多1MiB／2000行／32列。Markdown需表头分隔行，忽略代码围栏，保留数据所在物理行号；多个表用0基table选择。键和值由明确映射指定，不从自然语言推断。Markdown转义管道符支持`\|`，不承诺复杂HTML表或任意Markdown语法解析。

CSV／TSV保留引号内换行，并记录每条数据记录起始物理行；R1等引用仍按数据记录计数，不按物理文本行。Markdown文件sha与规范化后Table快照sha分别保留，不混为相同字节摘要。

## 版本化REST及OpenAPI

独立服务仅绑定127.0.0.1，默认8787，不占用Studio端口。无公网监听、鉴权或生产部署功能。路径契约如下：

| 路由 | 请求／返回 |
| --- | --- |
| POST /v1/verify/claim | verify_claim的request内容直接作为JSON正文。 |
| POST /v1/verify/report | `{records:[...]}`，宿主配置冻结。 |
| POST /v1/verify/table | compare_tables的request内容。 |
| POST /v1/evidence/search | find_evidence的request内容。 |
| GET /v1/jobs/{id} | 已完成任务的状态及report_id。 |
| GET /v1/reports/{id} | 原始完整核验结果。 |

POST同步完成，返回`{job_id,report_id,result}`；核验拒绝也是HTTP200，调用方必须判断result.allowed或内部终态，不能仅看HTTP状态。配置／输入错误HTTP400，超大HTTP413，未知或过期id为404。`/openapi.json`提供可导入的OpenAPI3.1契约，`/health`提供服务与0.6.0版本。

仓库另附`connectors/openapi.json`及`connectors/openapi-3.0.json`两个已通过规范验证的静态版本。只接受OpenAPI3.0的低代码工具可导入后者；导入后由管理员修改server地址。请求字段与本地服务相同。

请求最多8MiB；单表继续1MiB。任务仅进程内保存，最多16个且合计32MiB，按先入先出淘汰，服务重启即失效。无后台队列、持久化或发布；id是本地临时定位，不是授权或防重放令牌。读取任务不会延长保留时间。

示例：

```python
import json
from urllib.request import Request, urlopen
body={'records':[{'model':'Model A','version':'v1','accuracy':'91','ref':'1'}]}
request=Request('http://127.0.0.1:8787/v1/verify/report',
                data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
result=json.load(urlopen(request))['result']
if result['allowed']:
    final_records=result['output']
else:
    raise ValueError(result['code'])
```

## README benchmark CLI与GitHub Actions

CLI check选择原表和README中的结构化表，支持--source-table、--claims-table和可选--unit原列:答案列。退出码0=全通过，1=需复核，2=配置／输入错误。--format支持json、markdown及github注解。对内置故意错引样例应输出：

```text
::error file=connectors/README.md,line=7,title=CITATION_KEY_MISMATCH::…建议原表行(1基)=1
OmniAgent: 0/1 verified
```

CI样例`.github/workflows/evidence.yml`真正运行CLI并断言退出码、README第7行和建议原表第1条。它故意保留失败用例做回归，因此测试工作流会验证预期拒绝而整体通过；消费方的实际门禁使用根目录`action.yml`，不捕获失败码：

```yaml
- uses: actions/checkout@v4
- uses: ./
  with:
    source: results.csv
    claims: README.md
    keys: model:model,version:version
    value: accuracy:accuracy
    citation: ref
```

异仓库使用时把`uses: ./`替换成审核过的本仓库版本或提交。Action引用本项目目录作为PYTHONPATH，不安装系统软件；只生成日志注解，不写PR评论。工作流文件已提供，本轮未推送、未触发GitHub线上执行。

## MCP客户端配置

先在指定Python中安装本项目及可选mcp，再将配置中的python替换为该解释器绝对路径，将策略文件替换为绝对路径。服务进程无需访问当前项目文件：证据文本在宿主策略中，探索请求直接提供内容。

- Claude Desktop／Cursor：参考`connectors/mcp/claude-cursor.json`的mcpServers配置。
- Claude Code：同样的stdio命令及参数，通过客户端MCP配置添加；无需编写原生插件。
- Codex：`connectors/mcp/codex.toml`，mcp_servers.omniagent。
- VS Code：`connectors/mcp/vscode.json`作为项目.vscode/mcp.json配置参考。
- OpenClaw：`connectors/openclaw/SKILL.md`提供CLI技能，也可接同一MCP服务。

以上客户端只提供配置与可用协议路径，本轮未在各客户端UI逐个实机连接。真实协议验证通过`python -B -m connectors.smoke_mcp`使用官方ClientSession启动stdio子进程，列举并调用六工具；这不等于客户端UI均已兼容验收。

## Python Agent框架

`connectors/sdk_tools.py`为真正SDK对象工厂，宿主通过policy固定策略；工具输入只有records_json。示例均不调用Agent.run、LLM或服务商API。安装对应框架后运行：

```text
python -B -m connectors.sdk_demo openai
python -B -m connectors.sdk_demo crewai
python -B -m connectors.sdk_demo autogen
python -B -m connectors.sdk_demo ag2
python -B -m connectors.sdk_demo llamaindex
python -B -m connectors.sdk_demo langchain
```

分别使用OpenAI Agents的function_tool、CrewAI自定义Tool、AutoGen Core FunctionTool、AG2 Tool、LlamaIndex FunctionTool、LangChain StructuredTool。每个示例在本地调用工具检查正确／错引报告，并演示成功工具调用后最终内容改变时由宿主再次核验拒绝。框架对象可注册到既有Agent，但模型是否会调用它不构成强制门禁。参考[OpenAI工具文档](https://openai.github.io/openai-agents-python/tools/)、[CrewAI工具](https://docs.crewai.com/en/learn/create-custom-tools)、[AutoGen工具](https://microsoft.github.io/autogen/stable/user-guide/core-user-guide/components/tools.html)、[LlamaIndex工具](https://developers.llamaindex.ai/python/framework/module_guides/deploying/agents/tools/)。

当前AG2 1.4使用ag2.tools.tool及ToolCallEvent；同时保留旧autogen.tools.Tool入口的适配分支，旧版本分支未在本轮另装验证。`connectors/langgraph_demo.py`还提供真实StateGraph最终状态条件路由，正确报告进入deliver，改引用后进入review，无模型节点。Deep Agents可沿用既有宿主接入，也可挂同一LangChain工具后由宿主执行最终verify。

## Dify插件与低代码工作流

`connectors/dify/`包含manifest、provider配置、真实ToolProvider／Tool实现、图标、入口及requirements。管理员provider配置policy_json是宿主策略；工具参数仅records_json，不能改变策略。参考[Dify官方插件规范](https://docs.dify.ai/en/develop-plugin/dev-guides-and-walkthroughs/tool-plugin)。

为避免依赖尚未发布的PyPI0.6.0版本，提供本地构建脚本，把当前SDK复制到插件vendor：

```text
python -B -m connectors.dify.build /ABS/NEW/EMPTY/BUILD-DIRECTORY
```

目标必须不存在，避免覆盖；生成目录包含自足SDK。可在Dify插件开发环境安装requirements后由官方plugin CLI打包并在自己实例侧载；本轮仅本地构建和真实Dify SDK Tool.invoke烟测，不连接daemon、不发布Marketplace或上传插件。

构建目录已额外通过真实Dify PluginRegistration加载，检查manifest、provider、工具声明、Python子类及图标路径。该本地注册测试不等于Dify平台导入验收。

`connectors/workflows/dify.yml`提供可导入工作流：输入records_json→HTTP核验→解析→allowed分支→输出或复核。`connectors/workflows/n8n.json`提供Manual Trigger→候选→HTTP核验→拒绝未通过结果的节点。两者不含模型节点和外部消息动作。部署容器时必须由管理员把API URL改为能到达本机服务的地址／受控转发；127.0.0.1不会自动指向另一容器，示例host.docker.internal不是所有部署的保证。未实机导入Dify／n8n平台，按配置交付。

## 6.2全部平台接入矩阵

“可调用”表示对应代码入口存在；实测记录见交付清单。客户端／平台UI未部署时明确标作仅配置，不称原生插件全部验证。

| 平台 | 至少一条可用路径 | 本轮验证边界 |
| --- | --- | --- |
| Claude Code | MCP stdio六工具／CLI | 客户端仅配置；协议独立烟测 |
| OpenAI Codex | MCP TOML／CLI | 客户端仅配置 |
| Cursor | mcpServers JSON | 客户端仅配置 |
| Claude Desktop | mcpServers JSON | 客户端仅配置 |
| Dify | 自定义工具插件／OpenAPI／工作流DSL | 实际SDK Tool.invoke；平台未部署 |
| OpenAI Agents SDK | sdk_tools.openai_tool | 本地真实工具调用，不运行模型 |
| CrewAI | sdk_tools.crewai_tool | 本地真实工具调用，不运行Crew／模型 |
| AutoGen | sdk_tools.autogen_tool | 本地真实工具调用，不运行Agent |
| AG2 | sdk_tools.ag2_tool | 本地真实工具调用，不运行Agent |
| LlamaIndex | sdk_tools.llamaindex_tool | 本地真实工具调用，不运行检索模型 |
| n8n | 导入workflows/n8n.json | 仅配置，HTTP服务可独立调用 |
| Coze／扣子 | API插件导入/openapi.json，选择verify_report | 仅配置；插件地址需平台能访问的受控服务 |
| FastGPT | HTTP工作流POST /v1/verify/report，判断result.allowed | 仅配置；正文records来自既有候选节点 |
| Open WebUI | 导入connectors/open_webui.py，服务端设置OMNIAGENT_POLICY | 可调用工具类；UI未部署 |
| OpenClaw | 安装所附SKILL.md调用CLI，或MCP | 仅技能配置 |
| GitHub Actions | 根action.yml及evidence.yml | 本地运行同一CLI／断言，未触发线上CI |
| VS Code | mcp/vscode.json | 仅客户端配置 |
| 飞书 | bots.payload('feishu', audit)生成消息内容 | 离线生成，不发送、不配置机器人 |
| 企业微信 | bots.payload('wecom', audit) | 离线生成，不发送 |
| 钉钉 | bots.payload('dingtalk', audit) | 离线生成，不发送 |
| Excel／WPS | 导出UTF-8 CSV/TSV运行CLI；可选产品intake读取xlsx | CSV路径实测；不是Office/WPS原生插件 |

## 验证与局限

运行`python -B -m unittest tests.test_bridge -v`可验证标准库桥接、Markdown/CSV物理行号、全部六REST路由、宿主配置不可覆写、内存淘汰、README真实CLI诊断及离线机器人内容。可选`tests.test_bridge_sdk`只执行已安装SDK；不把未安装当通过某平台。跨平台Smoke、安装日志和依赖版本留在任务交付目录，由最终交付清单区分实际成功、仅配置与未实机。

本轮没有凭据、付费模型、消息外发、线上发布或Git推送。当前API为本地开发接入，不是公网多租户生产服务。自然语言抽取／格式扩展由产品intake层负责，此桥接层仅对明确的结构化记录作确定性核验。

### 2026-12-13实际验证记录

| 接入 | 实际版本／结果 |
| --- | --- |
| MCP | mcp1.30.0；真实ClientSession启动stdio服务，列举并调用六工具，正确通过／错引拒绝，候选覆写宿主策略被拒绝。 |
| OpenAI Agents | 0.27.0；真实FunctionTool调用通过／拒绝及改变最终记录的再次拦截。 |
| CrewAI | 1.15.52；真实工具run通过／拒绝，最终记录再次核验。首次依赖安装因LanceDB下载摘要不符失败，正常重试通过校验后安装成功，未绕过校验。 |
| AutoGen Core | 0.7.5；FunctionTool.run_json真实调用通过／拒绝。 |
| AG2 | 1.4.1；真实ToolCallEvent／ConversationContext执行通过／拒绝。 |
| LlamaIndex Core | 0.14.26；FunctionTool.call真实调用通过／拒绝。 |
| LangChain Core | 1.9.4；StructuredTool.invoke通过／拒绝。 |
| LangGraph | 1.3.3；真实StateGraph正确deliver、错引review。 |
| Dify Plugin | 0.11.1；真实Tool.invoke通过／拒绝，自足构建目录PluginRegistration加载成功；平台未部署。 |
| OpenAPI | 3.1及3.0.3静态契约均经openapi-spec-validator0.9.0校验。 |
| REST／CLI | 本地真实HTTP六路由、临时任务淘汰及超过8MiB的合法存储结果读取；README第7行错引及第1条原记录建议验证通过。 |

可选SDK使用独立环境；标准库测试环境不会装齐所有框架，跳过项在测试输出中明确标记。SDK日志、依赖锁及文件摘要在OA-08 Worker交付清单中；耗时与构造用例不构成真实模型错误率或所有平台UI兼容性的证明。
