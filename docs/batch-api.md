# OA-06 跨表核验 SDK

标准库、CPU、无文件写入、网络或环境修改。公开入口为 `from studio.batch import audit`，输入是两个已构造的 `studio.tables.Table` 冻结快照。Table 原有 UTF-8 CSV/TSV、BOM、1MiB／2000数据行／32列限制继续生效。SDK 不修改两个快照，不猜测字段、版本、单位或领域含义。

```python
from studio.tables import Table
from studio.batch import audit

source = Table(b'id,version,value,unit\nA,v1,72,ms\nA,v2,72,ms\n', 'source.csv')
claims = Table(b'id,version,answer,unit,ref\nA,v2,72,ms,R1\n', 'answers.csv')
result = audit(source, claims, keys=[[0, 0], [1, 1]], value=[2, 2],
               unit=[3, 3], citation=4)
assert result['rows'][0]['code'] == 'CITATION_KEY_MISMATCH'
assert result['rows'][0]['suggestion'] == 1
corrected = audit(source, claims, keys=[[0, 0], [1, 1]], value=[2, 2],
                  unit=[3, 3], citation=4, overrides={'0': 1})
assert corrected['rows'][0]['status'] == 'COMPLETE'
```

## 参数与索引

`audit(source:Table, claims:Table, *, keys:list[list[int]], value:list[int], unit:list[int]|None=None, citation:int|None=None, overrides:dict[str,int]|None=None) -> dict`

| 参数 | 契约 |
| --- | --- |
| keys | 至少一组 `[原表列索引, 答案表列索引]`；所有映射均0基。所选键逐字段、原字符串精确匹配，必需非缺失。 |
| value | 一组 `[原表值列, 答案表提交值列]`。 |
| unit | 可选的一组单位映射；选定后原表同组及答案的单位均必需，按原字符串严格比较。None表示不核验单位。 |
| citation | 可选答案表引用列，内容仅允许ASCII `1`、`2`或大写 `R1`、`R2`等，按数据记录计数，表头不计。空串、空白、0、负数、前导零、加号、小数、指数、小写r、Unicode数字及越界均不可通过。 |
| overrides | 键为规范0基答案行索引字符串，例如`'0'`；值为有效0基原表行整数。更正可以替换非法原引用，仅改变实际证据行，不能修改键、值或单位。未设citation时也可覆盖自动匹配行。 |

同一张表内所有键、值和单位列必须互不重复；citation不能兼作答案的其他所选列。映射必须为长度2的list；拒绝负数、越界、bool等索引。不合法配置或override整次抛中文ValueError，不返回混合的部分结果。调用方不传override时无需人工步骤。

**仅所选键是本轮全部必需身份／条件，未选列完全不参与判定。** 这与单表Table.evaluate将其余所有列视为条件不同。宿主需把产品、版本、时间、批次、测试条件等必要身份明确纳入keys；遗漏版本就无法保证版本隔离。CSV引号内换行仍是一条数据记录。

## 选择证据与判定顺序

无citation时对所有所选键建立索引，自动选择同键原表中位置最早的行。显式引用模式始终使用引用的行，非法引用不会静默退回自动匹配。人工override优先使用更正行，同时保留原引用。

依次判断：答案键缺失；无法选择原行；实际引用行的键不符；同键组缺值／缺单位；同键组存在不支持格式；同键组值／单位冲突；答案值或单位缺失；答案单位错误；答案值错误；全部一致完成。同一错误行存在多个问题时只返回上述顺序的首个code，而非罗列全部问题。

完整同键组的任何原表记录缺值或缺少已选单位，统一保守INCOMPLETE，即使该行未被引用，也不能忽略。不同键或必需键未知的原表记录不加入目标组，不污染完整组。完整重复组的普通十进制等值允许通过；不同值或不同原单位CONFLICT，不挑选“恰好匹配”的一行绕过冲突。不支持数字格式的单行组为INCOMPLETE，多行组为CONFLICT；两者均不给建议。缺失的优先级高于同组其他冲突。

`suggestion`仅在组完整无冲突，且答案当前的全部键、值及所选单位均能被支持时，返回最早的可用原表行。它不提供修改答案后的假想证据；答案值错、单位错、组缺失或冲突时为null。同值错版本的引用不能通过，但另一个正确版本的行若能完整支持现有提交，可作为建议。建议不会被自动应用。

## 状态与code

| code | status | 含义 |
| --- | --- | --- |
| MATCH | COMPLETE | 实际证据行及整个同键组均支持当前提交。 |
| CLAIM_KEY_MISSING | INCOMPLETE | 答案必需键为空或未知，reason给出字段名。 |
| KEY_NOT_FOUND | INCOMPLETE | 自动模式下原表没有完整同键组。 |
| CITATION_INVALID | INCOMPLETE | 显式引用空、格式非法或越界，且无合法人工更正。 |
| CITATION_KEY_MISMATCH | INCOMPLETE | 实际引用行身份／条件不符，reason给出字段、实际值和要求值。也适用于人工更正行或其键缺失。 |
| GROUP_MEASUREMENT_MISSING | INCOMPLETE | 同键组任意行缺值或缺所选单位，reason给出0基原表行和缺失字段。 |
| SOURCE_VALUE_UNSUPPORTED | INCOMPLETE／CONFLICT | 单行／多行同键组有不支持的数字格式或精度，不能确认有效值。 |
| GROUP_CONFLICT | CONFLICT | 完整同键组存在不同值或不同原单位。 |
| CLAIM_VALUE_MISSING | INCOMPLETE | 答案提交值缺失。 |
| CLAIM_UNIT_MISSING | INCOMPLETE | 答案所选单位缺失。 |
| UNIT_MISMATCH | OUTPUT_MISMATCH | 答案单位不同，reason给出原单位，不做换算。 |
| VALUE_MISMATCH | OUTPUT_MISMATCH | 答案值不同或数值格式不支持，reason给出应核对的原值。 |

数值／缺失语义直接复用Table 0.3的解析规则：普通有符号十进制，整数和小数各最多128位，Fraction精确比较；不接受科学计数、非有限数、分组千位数、`.5`或数字首尾空白。其他文本按原样精确比较，支持`passed`、`3 stars`等，不抽取子数字，不换算单位、不设容差。缺失标记沿用Table的空串、N/A、NA、NaN、null、none、unknown、not available、not applicable、?、-、--、—、未知、缺失、未提供（strip＋casefold）。明确0与false不是缺失。

## JSON字段与可复核引证

顶层字段：

- `rows`：与答案数据行等长、同顺序的结果列表。
- `source`、`claims`：各自的`id,name,sha,columns`。sha为原始字节SHA256，columns仅在这里保存一次。
- `task`：规范化的`keys,value,unit,citation,overrides`，记录宿主选择。
- `evidence`：以0基原表行字符串为键的共享引证池。每个值是该行所有所选键、值、单位的逐格引用列表；不含未选列。同一原表行只存一次。

每个rows元素：

| 字段 | 内容 |
| --- | --- |
| index | 答案行0基索引。 |
| status / code / reason | 四种终态、上表code、简明中文说明；reason中的字段名和值最长预览80字符，完整原值在引用中。 |
| lookup | OA-06.1新增：未被override更正的空白引用按条件独立查询的结论枚举；其他场景为null。它不替代status/code，不表示引用已补齐，详见下表。 |
| source | 本轮实际选择的原表行0基，无法选择为null。被拒绝的引用也保留行号，不能把非null理解成已验证。 |
| suggestion | 能支持现有提交的正确原表行0基，否则null；COMPLETE时也可返回最早可用行。 |
| original_citation | 原答案引用格的完整原字符串，未配置citation时null。 |
| original_source | 应用override前的有效引用行；非法引用为null；自动模式为原自动选择行。 |
| override | 未更正时null；更正时`{from: 原行或null, to: 更正行}`。原字符串仍保留在original_citation及答案引用中。 |
| claim_citations | 答案所有所选格和可选引用格的逐格引用列表。 |
| evidence_rows | 去重后的0基原表行索引列表，用`evidence[str(index)]`取对应引证。最多3行，按需包含实际引用、有效建议、组首行及一条足以阻断的记录；非法引用的source为null时仍可提供有效建议的引证。 |

每个单元格引用包含`table_id,sha,row,col,raw`，row／col均0基，raw为冻结快照中的完整原始格值。字段名从顶层columns[col]获得，避免长表头在每格重复。缺值、单位冲突、长数字或文本均可回到原始格核对。引证池只记录本次判定用到的行，不是全组导出，也不声称列出了全部错误。

## OA-06.1 空白引用的独立查询

配置citation时，原引用格为空串或仅由空白字符组成（`str.strip()`后为空），且未设置该答案行的override，结果始终为`INCOMPLETE / CITATION_INVALID`、`source=null`、`original_source=null`；原引用字符串原样保留。即使查得匹配，也不会静默完成。reason直接说明“引用缺失”以及“按条件独立查询”的中文结论。

| lookup稳定枚举 | 独立查询结论 |
| --- | --- |
| CLAIM_KEY_MISSING | 答案必需键为空或未知，不能构造完整条件。 |
| KEY_NOT_FOUND | 原表没有完整同键记录。 |
| MEASUREMENT_MISSING | 同键原表记录缺值或缺已选单位。 |
| SOURCE_VALUE_UNSUPPORTED | 同键原表包含不支持的数字格式／精度。 |
| GROUP_CONFLICT | 同键原表值或单位冲突。 |
| CLAIM_VALUE_MISSING | 答案值缺失。 |
| CLAIM_UNIT_MISSING | 答案单位缺失。 |
| UNIT_MISMATCH | 答案单位与原表不同，reason给出要求单位。 |
| VALUE_MISMATCH | 答案值不匹配，reason给出应核对原值。 |
| MATCH | 原表有明确证据支持现有答案，suggestion给出该行；仍缺显式引用。 |

枚举按上表顺序判断，单位错误优先于值错误；同键缺失优先于冲突。只有lookup=MATCH时才给建议。存在匹配组时保留组首行及相关缺失／冲突／格式问题witness，仍通过evidence_rows访问共享引证；无记录或答案键缺失时没有可引用原行。独立查询不把witness当作实际引用source。

非空非法格式（例如`bad`、` 1`）或越界引用沿用原行为，lookup=null。合法引用、无citation自动模式及已设置override的答案行也为lookup=null，保持原判定与更正逻辑；人工更正空白引用后仍记录原空白、from=null及新的to行。

本轮新增3项回归，覆盖同一答案表内空白／纯空格／合法／非法／越界引用混合、全部lookup枚举、witness逐格摘要核对、建议有效性和空白引用人工更正。修复前新增测试因缺少lookup出现3个错误；修复后保留原22项，批量25项及当前全量164项均通过。

## 嵌入、复杂度与实际验证

工程根目录运行：

```text
python -B -m examples.batch_demo
python -B -m unittest tests.test_batch -v
```

示例展示同值错版本拒绝、人工只改证据行后通过、错误提交值仍被拒绝，以及无引用列时自动匹配。调用方可直接把返回字典JSON序列化，模块不生成报告文件或启动UI。

按原表分组预计算，再逐答案查索引，不对每个答案调用全表Table.evaluate。设原表S行、答案C行、所选K列，分组和查找工作量为O((S+C)K)，精确数字长度受128＋128位限制；不复制重复组到每条答案。每条答案最多引用3个原行，所有原格共享一次，字段名也仅顶层保存一次；reason使用有界预览，完整raw在引证池保真。输入快照及输出空间随输入格内容和(S+C)K增长。标准库字典采用通常的均摊查找，不提供实时执行保证。

原创回归覆盖2000个不同组、2000条完整重复记录、长表头输出界限、严格引用及人工更正、跨版本同值、缺失与冲突、建议必须支持现有提交、精确长小数、文本、非法参数及逐格hash重建。这些测试验证通用机械合同，不证明领域数据真实；本轮不涉及PDF、模型推理、网络或GPU。

2026-12-13本机实测：批量回归22项、当前全量161项通过；示例更正前为CITATION_KEY_MISMATCH／VALUE_MISMATCH，更正后为MATCH／VALUE_MISMATCH。2000行不同键与2000行完整同键重复的audit调用分别约0.052秒和0.048秒，均完成2000行；原表引证池分别2000行和1行。这是一次本机运行的观测，不是性能保证。另有50万字符原值被2000条错误提交共同引用的回归，确认原值只在共享池中保留一次。
