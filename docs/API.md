# OmniAgent 0.2.1 离线校验接口

仅支持 research 域的一组存在性查询，不执行搜索、PDF 提取、模型或在线工具调用。严格解析器为 `omniagent.contracts.loads`；调用 API 时不要先用宽松的 JSON 解析器丢失重复键。所有未知字段、重复 ID、未知域字段、错误值类型均以 InputError 和字段路径拒绝。默认离线且不导入 probe、bench。

## API

```python
from dataclasses import asdict
from pathlib import Path
from omniagent.contracts import loads
from omniagent.evaluate import check_untrusted
from omniagent.host import read_sources, make_receipts

candidate = loads(Path('examples/research/task.json').read_text(encoding='utf-8'))
sources = read_sources('examples/research/sources')  # 宿主决定，不能来自候选
receipts = make_receipts(sources)  # 宿主根据实际材料生成
host_task = loads(Path('examples/research/host-task.json').read_text(encoding='utf-8'))
decision = check_untrusted(candidate, sources, receipts=receipts, expected_task=host_task)
print(asdict(decision))
```

`check_untrusted` 要求宿主独立提供 expected_task（任务 dict 或 parse_task 返回的不可变 TaskSpec），候选 task 与其不一致立即以 HOST_TASK_MISMATCH 拒绝。宿主任务不能取自候选自身。CLI 对应 `--task host-task.json`。`check(data, sources)` 不传 expected_task 时仅为可信开发者任务演示入口；面对模型提交必须改用强制锁定入口。

API 返回不可变 Decision；合同错误抛 InputError，读文件错误由 read_sources 抛 OSError，CLI 将其转为不同终态。省略 receipts 时 check 从当前 sources 创建回执。宿主可以传入历史 Receipt，但每个字段必须与当前实际快照重算结果严格同类型且相同，否则对应证据 INVALID。重复回执 ID 为合同错误。纯离线读取回执的 duration_ms、charged 为 0，tool 为 read_structured，run_id 与快照摘要绑定；不是实际远程工具调用记录，不消耗任务的调用预算。

CLI 源目录内每个 `.json` 文件的文件名（去扩展名）就是 receipt_id。每个源文件包含 paper、revision（实验所属论文版本）、source_revision（该正文/SI 的独立修订）、records，可选 uri。每条 record 包含 locator、sample、experiment、field、value、unit、status。locator 是源内唯一稳定键，可直接回读对应 JSON 记录；uri 可保存公开原文地址。示例见 examples/research/sources/source.json。

源记录中的归属是宿主已确认的人工结构化标注，不是从 PDF 自动推断。Binding 必须以 receipt_id 和 locator 回指这一记录，其 group 的 paper/revision/sample/experiment 必须与该实际记录一致。正文与 SI 可有不同 source_revision、独立摘要，仍归属同一个实验。删掉记录、来源、定位或绑定均不能继续作证。该版本不支持跨源别名映射或从不含归属的文字自动生成绑定。

## 规范化与证据

注册字段为 rate、light、donor_added，验证器分别为 rate_v1、text_v1、explicit_bool_v1。None 表示 unknown，缺记录为 missing，显式 false 为布尔值；数字 0 不可冒充布尔。rate 接受有限非负十进制数或字符串，light 接受非空文本，donor_added 仅接受布尔或 null。required 非空且无重复；过滤字段必须属于 required。预算必须为非负整数，拒绝 bool。scope 必须明确 paper、revision、sample；分组固定为这三项加 experiment。未知组键不参与连接。

rate 使用 Decimal 精确换算，不预设误差。**限定数值输入仅为十进制字符串或整数**；API 拒绝 Python float，公开 loads 拒绝所有 JSON 小数/指数数字字面量并给出路径。解析器保留非法 token 字符串，不先构造 Decimal，因此超出 Decimal 指数容量的正负指数也按完整路径报 InputError、CLI INVALID_INPUT/3。小数请写成字符串如 "0.028"。来源、候选、规范化值和过滤值执行同一规则，回执在校验原值类型后才生成，因此不存在先转 float 再转 Decimal 的精度损失。相同精确字符串可回放，不同精确字符串不能同值放行，来源改动会改变摘要。

支持 umol/h、μmol/h、mmol/h、mol/h；质量归一支持 umol/g/h、μmol/g/h、mmol/g/h、mol/g/h，以及 μmol·g⁻¹·h⁻¹ 和 mmol·g⁻¹·h⁻¹。分别规范化为 umol/h 与 umol/g/h，二者绝不互换，同组同字段量纲不同会形成冲突。normalized 是 raw 换算到规范单位后的值；Evidence.unit 是 raw 的单位。数值输出统一使用十进制字符串。

**数值边界**：普通非负十进制字符串，语法为 `(0|[1-9][0-9]{0,127})(\.[0-9]{1,128})?`；整数也最多128位。禁指数、前导零、正负号、空白、省略整数/小数部分等形式。最小可表达正数是小数点后第128位为1的普通小数；下一位即越界拒绝。所有来源、候选、过滤值与直接 normalize 调用均执行该校验。公开 loads 另拒绝超过128位的 JSON 整数 token。规范化结果也要满足同一范围，换算后溢出上界的记录为 INVALID 而非可用值。运算前已限制位数和指数，Decimal 另启用 Inexact/Rounded/Underflow/Overflow 陷阱。没有静默舍入、下溢补0或上溢为无穷的路径。正常高精度十进制字符串和毫摩尔/微摩尔换算保留。

每条 Evidence 的原始值、单位、字段、状态及其绑定都与宿主记录核对。所有已读且回执有效的同组宿主记录都参与冲突检测，候选省略反证不能隐藏冲突。相同规范值去重，不增加权重。撤回由宿主 status=withdrawn 表达；候选不能自行撤回宿主反证。未观察或未提供给宿主的外部资料不在结论范围内。

Finding 区分 PASS、FAIL、MISSING、UNKNOWN、STALE、INVALID、CONFLICT。组键 unknown 的诊断在 gaps，无法构造已知组时返回 INCOMPLETE。存在通过全部 required 和过滤的组则 COMPLETE；否则存在相关未决冲突且该组没有已知失败过滤项则 REVIEW；其余 INCOMPLETE。每次全量重算，不承诺增量缓存、数据库、回放事件日志或跨调用历史管理。

成功响应的 citations 含原始值、原单位、规范值、规范单位、定位、组键、绑定 ID、来源修订及 artifact_sha256。**artifact 是宿主规范 JSON 快照**：UTF-8、ensure_ascii=False、sort_keys=True、separators=(',', ':')；摘要不等于带缩进原文件的字节摘要。用 host.canonical(source)、host.digest 复算，receipt.input_snapshot 保存完整规范快照。定位可从原 JSON records 按 locator 重建。

可选 proposed_claims 是 Claim 数组：field、normalized_value、unit、eids、transform_id。可将成功响应的 claims 原样作为提交模板。检查器比较实际答案、单位、字段、转换版本和证据集合；多条同值支持时模板含全部有效引用，按 ID 排序。遗漏、改值、改单位、换到另一组真实引用均为 OUTPUT_MISMATCH，响应 claims 为空。候选不给 proposed_claims 时输出宿主重算的固定模板。此版本不支持任意自由文本答案。

## 复验边界

成功只表示给定宿主可信结构化记录在单组内自洽，不证明论文正确、标注真实或来源完备。examples/real_conditions 采用人工转录的论文数据，其余示例为合成数据。API 的宿主方必须防止候选替换 sources/receipts；hash 不是签名或权限控制。
