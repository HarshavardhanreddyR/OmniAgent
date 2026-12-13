# Synthetic energy-per-request example

## English

This offline example verifies invented energy-per-request
measurements for two builds of the same API.

All records are synthetic. No real measurements, private logs,
model credentials or external services are used.

| Reference | API | Build | Energy | Unit |
| --- | --- | --- | --- | --- |
| R1 | cart | v1 | 12 | J/request |
| R2 | cart | v2 | 12 | J/request |

Both builds report the same numerical value. However, a
reference belonging to one build cannot support the other.

### Expected results

| Case | Allowed | Code | Explanation |
| --- | --- | --- | --- |
| Correct reference | Yes | MATCH | Values, units and references match. |
| Wrong reference | No | CITATION_KEY_MISMATCH | R2 belongs to v2, not v1. |
| Missing unit | No | MISSING_FIELD | The required unit field is absent. |

## 中文

本离线示例验证同一 API 的两个构建版本的虚构单次请求能耗数据。

所有记录均为合成数据，不使用真实测量数据、私有日志、
模型凭据或外部服务。

两个构建版本的单次请求能耗均为 12 J/request，
但一个构建版本的引用不能作为另一个版本的证据。

### 预期结果

| 场景 | 是否通过 | 结果代码 | 说明 |
| --- | --- | --- | --- |
| 正确引用 | 是 | MATCH | 数值、单位和引用均匹配。 |
| 错误引用 | 否 | CITATION_KEY_MISMATCH | R2 属于 v2，而不是 v1。 |
| 缺少单位 | 否 | MISSING_FIELD | 缺少必需的单位字段。 |

## Reproduce / 复现步骤

From the repository root, after installing the local package:

在仓库根目录安装本地软件包后，运行：

```bash
python examples/energy_per_request.py
python -m unittest tests.test_energy_per_request -v
```

Expected example output / 预期示例输出：

```text
correct {"allowed": true, "code": "MATCH"}
wrong_reference {"allowed": false, "code": "CITATION_KEY_MISMATCH"}
missing_unit {"allowed": false, "code": "MISSING_FIELD"}
```

All three unit tests should pass without network access.

三个单元测试均应在无需网络连接的情况下通过。
