# OmniAgent 0.5.0 独立标准库 SDK

```python
from omniagent import Table, audit, EvidenceVerifier, __version__

assert __version__ == '0.5.0'
source = Table(
    b'id,version,value,unit\nA,v1,72,ms\nA,v2,72,ms\n', 'source.csv')
verifier = EvidenceVerifier(
    source, keys=['id', 'version'], value='value', unit='unit',
    expected=[{'id': 'A', 'version': 'v1'}, {'id': 'A', 'version': 'v2'}],
)
result = verifier.verify([
    {'id': 'A', 'version': 'v2', 'value': '72', 'unit': 'ms', 'ref': 'R2'},
    {'id': 'A', 'version': 'v1', 'value': '+072.00', 'unit': 'ms', 'ref': '1'},
])
assert result['allowed'] is True
assert result['code'] == 'MATCH'
assert result['output'][1]['value'] == '+072.00'
```

`omniagent.tables`和`omniagent.batch`包含迁入的Table与audit实现，不依赖studio，也不加载PDF、UI或第三方包。`studio.tables.Table`及`studio.batch.audit`保留兼容导出，指向同一对象。原离线检查器的其他模块仍可使用。SDK不启动服务、不读写文件、不持久化或发布结果；只使用标准库和CPU。

## 宿主冻结接口

```python
EvidenceVerifier(
    source: Table,
    *,
    keys: list[str],
    value: str,
    unit: str | None,
    expected: list[dict[str, str]],
    citation: str = 'ref',
)
```

keys、value及非None的unit按**原表真实表头名称**选择，区分大小写和空格；citation指定答案的显式引用字段，不要求原表也有该列。所有所选字段及引用字段名称必须非空且互不重复（按strip＋casefold检查歧义），总计不超过32列。keys至少一列，原表中的未选列不参与核验。宿主必须选齐版本、批次等必要条件，SDK不会自动推断。

expected必须是1至2000项的list，每个dict只能且必须含所有keys，值为非缺失字符串，完整组合键唯一，值文本UTF-8总计不超过1MiB。预期项只锁定身份／条件，不允许夹带value、unit、citation或其他字段。构造时不假设原表一定能支持每项；某预期在原表无证据时，候选提交仍会被拒绝。

构造器把预期键复制成不可变元组集合，复制字段配置，并从原表原始bytes建立独立Table快照。因此后续修改调用方的keys、expected列表／字典，或重赋原Table的私有存储，都不会改变该核验器的任务。冻结快照有自己的随机Table.id，但保留原始字节和source_sha。这里的冻结是接口数据隔离，不是对任意修改核验器自身私有属性的访问控制。

无效宿主配置抛中文ValueError，包括无效字段、列重叠、非字符串、预期重复／缺失、空预期、超限、非法Unicode等。构造后可多次verify，不累积状态；无人工override入口。

宿主字段名和预期身份值也禁止NUL，避免形成无法表示为合法Table的任务配置。

## 整份候选报告

`v.verify(records)`接受list[dict[str,str]]。每项字段集合必须**恰好**是全部keys＋value＋可选unit＋citation；字典字段顺序无关，报告行可乱序。所有字段值都必须为字符串，索引／数值也不能传JSON数字。

先检查候选结构、类型、UTF-8和体积，再逐项核对冻结范围：每个预期身份／条件必须恰好出现一次，不允许重复、漏项或范围漂移。空报告不能通过。随后将候选快照编码成CSV Table并调用audit，整份保留返回结果，只有所有行都是COMPLETE才允许输出。不会挑选部分正确行作为可用报告。

Table原有限制继续生效：原表和报告CSV各最多1MiB、2000个数据记录、32列；编码体积包括表头、CSV引号转义和换行。候选格文本先做有界长度检查；UTF-8非ASCII、引号及换行不会被改值。NUL等无法构造合法Table的内容结构化拒绝。

citation必须显式提供，内容严格为范围内的1基原表数据行整数或大写R1格式，表头不计。空引用、纯空白、0、前导零、负号、指数、越界和错版本同值引用均不通过。空引用仍可在完整audit中看到OA-06.1的lookup、建议与witness，但verify不会应用建议，也不会补齐引用。

原表同键部分缺值／缺单位保守阻断，完整同键不同值／单位冲突拒绝。不做单位换算。普通有符号十进制用Fraction精确比较，整数和小数各最多128位；不支持科学计数、非有限数、千位分组或浮点容差。其他文本原样比较，不抽取子数字。缺失标记与Table保持一致。详见[跨表核验合同](batch-api.md)及[Table合同](table-contract.md)。

## 返回值与拒绝码

返回字典始终JSON可序列化：

| 字段 | 契约 |
| --- | --- |
| allowed | bool；仅整份完整通过时为true。 |
| code | 成功为MATCH；失败为下表或audit的稳定原因码。 |
| reason | 中文解释。 |
| index | 可定位时为候选行0基索引；整份缺失等情况为null。 |
| report_sha | 仅通过时提供64位十六进制SHA256，否则null。 |
| source_sha | 宿主冻结原表原始bytes的SHA256，所有结果均提供。 |
| output | 仅通过时返回候选记录的独立副本，保留候选行序、字段字符串和原引用；拒绝时null。 |
| audit | 实际调用audit时提供其完整返回字典，包括全部行、共享引证池、lookup与任务；前置拒绝时null。 |

前置拒绝码按判定顺序：

| code | 原因 |
| --- | --- |
| INVALID_RECORDS | records不是list。 |
| TOO_MANY_RECORDS | 超过2000项。 |
| INVALID_RECORD | 某项不是dict。 |
| INVALID_FIELDS | 字段名不全为字符串。 |
| UNKNOWN_FIELD | 包含宿主未授权字段。 |
| MISSING_FIELD | 缺少规定字段，包括citation字段。 |
| INVALID_VALUE_TYPE | 字段值不是字符串。 |
| RECORDS_TOO_LARGE | 文本或最终CSV编码超过1MiB。 |
| INVALID_ENCODING | 候选含无法编码为UTF-8的Unicode。 |
| CLAIM_KEY_MISSING | 必需身份／条件为缺失或未知标记。 |
| OUT_OF_SCOPE | 完整组合键不在宿主expected中。 |
| DUPLICATE_ITEM | 同一预期项被重复提交。 |
| MISSING_ITEM | 未覆盖全部预期项，包括空报告。 |
| INVALID_TABLE_CONTENT | 候选不能表示为合法Table，例如含NUL。 |

结构检查依候选行序逐行进行；全部结构有效后才做范围覆盖检查，最后做CSV编码与audit。若audit有拒绝，整份code／reason／index取候选行序中的首条非COMPLETE结果，其他错误仍保留在完整audit中。可返回CITATION_INVALID、CITATION_KEY_MISMATCH、GROUP_MEASUREMENT_MISSING、SOURCE_VALUE_UNSUPPORTED、GROUP_CONFLICT、CLAIM_VALUE_MISSING、CLAIM_UNIT_MISSING、UNIT_MISMATCH、VALUE_MISMATCH等，沿用audit字段契约。

## 摘要与副本语义

成功时report_sha严格定义为：

```python
sha256(json.dumps(output, ensure_ascii=False, sort_keys=True,
                  separators=(',', ':'), allow_nan=False).encode('utf-8')).hexdigest()
```

字典字段插入顺序不影响摘要；候选行序、原字符串及引用写法会影响摘要。例如72与+072.00可精确数值等值通过，但输出与摘要仍保留各自原字符串。该摘要是内容指纹，不是语义去重、发布授权或签名；发布去重由上层处理。

输入候选、返回output、内部宿主配置相互隔离。修改输入或一次返回的output／audit不改变其他结果与后续核验。调用期间不支持调用方并发修改输入容器；核验器不会静默改值、补字段、改行引用或增补缺失项。

## 验证与范围

工程根目录运行 `python -B -m unittest tests.test_report -v`。原创回归覆盖公开0.5.0入口、旧路径同对象、阻断studio导入的隔离子进程、来源与任务冻结、乱序完整覆盖、重复／遗漏／范围漂移、未知／缺失字段、无效类型、显式空引用、错版本同值、冲突／部分证据、精确长小数、文本／Unicode／引号换行、超限、完整audit保留及副本隔离；另覆盖2000项预期的整份核验。

该接口只核验已声明的字段和预期清单，不能证明原表真实性。旧版 studio 导入路径仍可用。需要宿主分支与本地 SQLite 去重示例时，见[接入指南](host-integration.md)。
