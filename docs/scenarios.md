# OmniAgent Studio · 跨领域核验

在工程根目录执行 `python -m studio --open`。在首页点击“全部 27 项”打开本机表格工作台，不需要联网或模型。需要 PDF 时再按[启动说明](启动说明.md)安装依赖。数据不会自动保存。浏览器切换表格或刷新前请导出记录。

## 先看一个容易漏掉的错误

选择“软件工程”。R1 是提交 a7c1 在 Linux 上的测试结果，R2 是 b8f2 在同一环境中的结果。点击“更换引用”后运行，右侧标出不一致的提交号。只检查“失败”是否出现在表格里会接受这个答案。加上提交和环境两个条件就能识别误拼。再选择 R1 为目标、R3 为证据。两条记录都写着“通过”，仍然不能把 Windows 的测试用在 Linux 上。

- **自有数据**　下载样表或导入 UTF-8 CSV、TSV。表头不能留空或重复。选择答案列与可选的单位列，其余列全部参与分组。请先去掉无关备注，保留版本、对象、时间窗、分母、统计口径等决定含义的字段。点击 R 编号选择目标，右侧可更换取值证据。界面 R1 表示第一条数据，JSON 行列从 0 开始。
- **改值与冲突**　更改提交值再运行，证据齐全但答案不符会出现 OUTPUT_MISMATCH。同键出现不同值或单位会出现 CONFLICT。表格保留原始单位，没有自动换算。测试可使用数值、文本和负数。百分号等符号建议单列。
- **缺项补查**　选择暂时隐藏的条件，分别允许 0 次和 1 次。后端会在允许时重新解析冻结的原始字节。原本空缺的条件仍然缺失。页面始终可看原表，隐藏只针对本次核验输入。有限预算在这里演示单次受控重读。
- **原始记录**　“运行轨迹”可查看最近 30 次结果与引用。JSON 导出含表名、列名、摘要、原始引证及判定，可能包含敏感数据。表格导出供审计，不能回读为可信结果。服务内最多暂存 12 张表，关掉终端后清空。
- **其他行业**　[Table 接口](table-contract.md)允许任意列名。每次核验一个目标行中的一个值。当前表格适配器独立于科研命令行，不执行代码测试，不检查合同效力，也不独立验证数据提供者陈述的真假。

## 从自己的 PDF 生成核验表

在首页打开“原文摘录”，导入带文字层的原文，在“通用摘录”框选对象、条件、指标（含单位）、原文值。确认归属后加入一条记录。重复一次，点击“生成核验表”，再点“打开核验表”。每个单元格都由服务端从 PDF 词框回读。导出的引证带原文、文件摘要、页码与坐标。PDF 文字层可能有错，请比对原页。只有选定的四个片段进入表格，遗漏条件、框错列或人工分组错误仍可导致错误结论。

开发复现使用 [Vaswani 等，Attention Is All You Need](https://arxiv.org/abs/1706.03762) 第 8 页表 2，Transformer (big) 同一行的 EN-DE 和 EN-FR 两个 BLEU 单元格。人工分别框选并核对，28.4 与 41.8 属于不同翻译方向；跨列误拼得到 INCOMPLETE。此例仅使用本地原文，仓库没有附带论文。产氢表格的专用提取、原页重定位及补查见[文献工作台](演示指南.md)。

## Sources

2026-12-13 选取下列七个公开数据集的各六条记录。修改包括节选行列、翻译列名、把原数据字典中的单位及必要的序列说明列出。原字段值按文本保留。[目录](../studio/cases/index.json)中的 ref.sha 是上游原始文件 SHA-256，界面显示的是整理后的本地 CSV 摘要。上游链接可能更新。来源及许可按对应数据包的元数据列示，第三方数据各自保留原条款。以下节选仅用于核验演示。

| 表格及上游来源 | 选取字段与范围 | 数据包标示条款 |
|---|---|---|
| [NOAA GML · Mauna Loa](https://github.com/datasets/co2-ppm/blob/main/data/co2-mm-mlo.csv) | 2019 年 1–6 月，Date 和 Average，ppm | [NOAA 来源说明](https://gml.noaa.gov/about/disclaimer.html) |
| [World Bank WDI · SP.POP.TOTL](https://github.com/datasets/population/blob/main/data/population.csv) | 中国和日本 2018–2020 年，人口总数 | [World Bank CC BY 4.0 及附加条款](https://datacatalog.worldbank.org/public-licenses)，数据包整理 [PDDL](https://opendatacommons.org/licenses/pddl/1-0/) |
| [OurAirports](https://github.com/datasets/airport-codes/blob/main/data/airport-codes.csv) | 6 座机场，municipality、name 与 elevation_ft | [PDDL](https://opendatacommons.org/licenses/pddl/1-0/) |
| [World Bank WDI / OECD · NY.GDP.MKTP.CD，经 datasets 整理](https://github.com/datasets/gdp/blob/main/data/top-economies.csv) | 美国和中国 2018–2020 年，当年价万亿美元，保留该表精度 | [World Bank 附加条款](https://datacatalog.worldbank.org/public-licenses) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| [NASA GISTEMP 与 Met Office HadCRUT5，经 datasets 整理](https://github.com/datasets/global-temp/blob/main/data/annual.csv) | 2018–2020 年年度距平。GCAG 沿用该表标签，两个系列的基准期不同 | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| [U.S. Geological Survey · ComCat](https://earthquake.usgs.gov/fdsnws/event/1/query?format=csv&starttime=2020-01-01&endtime=2020-02-01&minmagnitude=6&orderby=time-asc) | 2020 年 1 月、最低震级 6 的查询中按时间排序，取 locationSource 为 us 的前 6 行，事件编号、UTC 时刻及深度 | [USGS 来源与署名](https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits) |
| [U.S. EIA · Brent FOB](https://github.com/datasets/oil-prices/blob/main/data/brent-daily.csv) | 表中最早 6 个观测日，美元/桶 | [PDDL](https://opendatacommons.org/licenses/pddl/1-0/) |

另有 20 张原创构造表，覆盖软件工程、机器学习、产品分析、保险条款、零售运营、企业财务、医院运营、教育评估、物流配送、制造质检、农业生产、城市交通、体育赛事、云服务、公共服务、电力运维、建筑工程、合同管理、社会调查、档案与出版。业务规则和数值均为演示而设。

## 回归检验

`python -m unittest tests.test_tables tests.test_scenarios -v` 覆盖表格合同及场景。27 张表逐张运行同组、跨组、改值、零预算缺项、一次补查，共 135 个构造检查，浏览器与接口均符合预期。原科研 [840 次离线评估](verification.md) 单独对账，扣除耗时后判定、调用、费用和评分一致。这些测试覆盖已知输入，不能估计在新领域的准确率。按完整条件连接并检查冲突已足以处理这些构造案例，尚无自适应策略额外收益的证据。
