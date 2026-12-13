# OmniAgent 0.2.1 离线补查与评测

Python 3.11+、标准库。所有补查都在本地回放。

```text
python -m omniagent run examples/offline/episode.json --sources examples/offline/sources --tools examples/offline/host-tools.json --task examples/offline/host-task.json --policy F --trace new-F-events.jsonl
python -m omniagent run examples/offline/episode.json --sources examples/offline/sources --tools examples/offline/host-tools.json --task examples/offline/host-task.json --policy D --trace new-D-events.jsonl
python -m bench.run --split dev --offline --out bench/runs
```

第一个示例初始为AAB，预算1，公开目录将空动作列在前面。F按缺项补到A的显式false，COMPLETE/0；D固定先空读，INCOMPLETE/1。反转目录时D改变，F仍按同一公开提示选A。测试另包含补回true、误导提示、unknown、超时、空回执、无解、相同输入去重、费用不足及末次调用先验后停。完整状态退出码沿用check；run的JSON顶层为decision、calls、cost_units、elapsed_ms、trace。All不能全读时为NOT_APPLICABLE/6。C没有产品入口，只存在bench弱对照。

episode包含candidate与catalog，宿主另外选择初始sources、冻结task和host-tools。catalog每项为不可变Action，包含opaque action_id、白名单tool、JSON args字符串、公开组/字段提示、kind（mapping/value）、费用上限和timeout_ms。提示不是证据。工具服务单独持有payload，实际调用后才回传source/binding/evidence的按ID显式更新。完整观察重新校验，只有A检查器能产生产品COMPLETE。新证据来源同样由宿主读入，归属必须有可重放的行绑定。

策略仅接PublicView：不可变TaskSpec、已观察Evidence、Finding、尚可执行的公开Action、剩余次数/费用及已调用ID/状态。没有tool service、未打开内容、实际隐藏绑定、gold、family、variant或可解性。固定目录和ID在每个家族四变体中不变，顺序不由隐藏正确结果计算。策略没有跨题记忆。这里是受控Python函数的数据流隔离，**不是对恶意Python插件的文件系统/进程沙箱**。宿主必须控制接入的策略与源文件路径。

调用前扣一次次数和费用上限，保守不退款；费用单位是模拟CPU夹具计数，没有实际支付。相同tool、规范args和输入快照去重；同一action_id本轮最多一次。超时和空回执仍计次。末次结果先检查，再判断耗尽预算。已有充分材料在预算0仍可完成。原有不可解决的冲突直接REVIEW。此版本不实现撤回动作目录中的重试、在线发现或通用控制器。

离线服务只复制固定响应，不运行任意命令。timeout可由夹具模拟，也在服务返回后按实测时长和任务/动作上限检测；不是抢占式线程终止，不能用于控制任意阻塞外部工具。JSONL按initial、observation、reserve、tool_result、terminal留证。文件必须新建，不覆盖已有轨迹。reserve先于tool_result，每次记录剩余预算、输入摘要、实际打开payload、最后状态和引用。

## 七组固定定义

| 组 | 行为 |
|---|---|
| C | 固定顺序、逐字段非空即完成；刻意不安全的评测弱对照，不能作为产品出口 |
| D | 固定顺序，严格校验器 |
| F | 公开提示命中缺项时，先选剩余缺项最少的已知组，再按覆盖/费用/目录顺序 |
| J | 先挑公开元数据与已知组完全相等的动作，未知不作相等证明；无匹配则按目录 |
| M | 尚有可负担mapping动作则先映射，之后按F |
| V | 已知可补字段时优先value；否则首个value，再回退公开目录 |
| All | 已有充分证据无需调用；否则目录必须能在相同剩余预算全读，读完再检；不足则不适用 |

每组初始观察、工具、目录、费用和次数上限相同。弱对照C会因错误提前完成少花调用，费用也如实报告，不能把它当可信方案。All在预算0–2只对部分题适用，另给所有方法在相同All适用ID子集的指标，不能比较不同分母。

v2的All资格在任何普通预算停止或单项费用过滤之前核对**整个公开目录**。需要补查且目录非空时，只要总次数或费用不能覆盖全目录，即零调用NOT_APPLICABLE/6；任何单独付不起的条目也不能被剔除。初始COMPLETE或阻断性REVIEW仍零调用返回，空目录不足仍INCOMPLETE。为保持运行器的同输入去重规则，All对重复tool+规范args的目录保守返回ALL_DUPLICATE_INPUT、NOT_APPLICABLE/6，不读取一个子集冒充全读；其他策略保持原动态去重。资格通过后按目录读全部条目；中途出现COMPLETE/REVIEW仍读余下条目，超时导致ALL_READ_FAILED/INCOMPLETE并清空claims，工具异常为ERROR。只有完整读取且最终严格检查通过才能报告全读完成。

## 独立评分与运行产物

bench/score.py不导入生产包，不读取PASS判定。它从宿主执行轨迹重建初始及已打开内容，将工具payload与固定host-tools核对，再独立按金标的允许组、实际值、单位与来源组合连接。数值用Fraction精确有理数，不使用默认28位Decimal乘法；接受范围独立限定普通十进制128/128。未执行的引用、跨组、改值、未决冲突或超预算均失分；无有效轨迹不得取得正确拒绝分，不可解标签不能被金标答案的存在覆盖。

评分器另核对实际提交的citations与claims.eids严格对应，逐项检查来源ID/版本/规范快照摘要、locator、原值及原单位、规范值及规范单位、归属、绑定ID和抽取器版本；明细删去、替换或改写均失分。C也提供真实逐字段明细，仍只按逐字段非空提前完成，因此可以保留跨组错误。完整reserve动作按冻结目录逐字段匹配工具、规范JSON输入、费用上限、timeout、kind和提示；调用/费用/余额/输入快照同步对账。仅JSON对象换序或空白不改变输入语义，重复键及非法数字拒绝。不可仅凭相同action_id接受别的工具输入。

--split dev固定为24题、6个人工家族，每家族四变体，调用预算0/1/2/3/5×七组，共840次。家族06/07只预留，未实跑测试集；没有声称独立泛化。run_id新目录在执行前写manifest、代码/数据hash、CPU与Python环境、公开任务/宿主工具/评分金标分离文件。保存每题prediction、实际答案、引用、轨迹、metrics.csv/json、逐家族结果、All共同子集与错误完成清单。

主指标是预标recoverable子集的正确联合完成比例，另报预算内solvable子集、覆盖率、错误完成、成功产出、正确处置、次数、模拟费用与本机实测P50/P95。分母0为null。100题完成60且正确54的算例、全拒绝/全完成/全错误、轨迹破坏、数值与引用篡改、重复语义和家族隔离均有回归。6个人工家族只作开发期探索，未做总体置信区间或自然错误率估计。没有为追分改变金标。
