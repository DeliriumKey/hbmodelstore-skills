# 个券查询与导出

先查 `GET /models/convertible-bond-qmc/dates`；默认最新完整截面，指定日期不回退。
截面默认20行、最多500行，`offset` 接续分页；按名称/代码 `q` 搜索，
`bond_type` 为 `cb`/`eb`。代码保留 `.SH`/`.SZ`；裸码有歧义时使用完整代码。
单券历史默认一年，`start`/`end` 最大3660自然日。

字段与定价解释按 [模型入口](../MODEL.md) 读取构建文档的“结果解读”，参数以 HTTP API 定义为准。
价格单位为每100元面值的元数值；`*_pct` 直接加 `%`，`*_rate` 乘100后显示百分比。
已公告强赎券的路径比例显示“—”，不与模拟概率混用。

截面和个券历史含 `underlying_code`（正股／换股标的）、`maturity_date`（到期日），
以及 `industry_standard`、`industry_code`、`industry_name`、`industry_as_of_date`。
行业为上个季度末的申万一级分类，季度内固定。截面查询 `industry_standard` 默认 `SW2021`，
可选 `SW2014`；单券历史使用默认 SW2021。季度末当天仍使用上季末，下一季度首日切换。
截面返回 `industry_frequency=previous_quarter_end` 和实际分类日期；
尚未补映射或当时无分类的券返回空值，不用最新分类或另一版本倒填。

生成截面网页时统一使用根目录的取数入口，自动分页并固定模型日：

```bash
python3 "$SKILL_DIR/scripts/query.py" /models/convertible-bond-qmc/cross-section \\
  --param limit=500 --all --output cross-section.json
```

内部版直接返回完整结果；外部版在 Windows 上自动读取同日 Wind Excel 行情，其他平台添加
`--market-workbook /绝对路径/market.xlsx`。只需模型结果时使用 `--model-only`。
接口与 Excel 的拼接由脚本完成，按证券代码和模型日匹配，不由 Agent 手工合表。
详见[统一取数](../../../references/data-access.md)。已有完整快照直接复用。
随后按[个券面板组件](pricing.md)或[行业截面面板组件](industry-snapshot.md)运行 `visualize.py`。

## 分析表格

需要在文字分析中插表时，用 `scripts/review.py` 直接生成 Markdown；不自行重拼列名或单元格。
读取已有完整查询结果即可，不要求另存派生统计 JSON。默认输出到终端，也可加 `--output table.md`。
展示范围按[分析说明](../analysis/valuation-review.md#研究呈现与后续)选择，下面是可选命令，不是必须逐一执行的流程。

```bash
python3 "$SKILL_DIR/models/convertible-bond-qmc/scripts/review.py" groups --input market.json
python3 "$SKILL_DIR/models/convertible-bond-qmc/scripts/review.py" industries --input cross-section.json --min-count 3 --limit 8
python3 "$SKILL_DIR/models/convertible-bond-qmc/scripts/review.py" bonds --input cross-section.json --limit 10
```

需要区间、历史或指定代表券时：

```bash
python3 "$SKILL_DIR/models/convertible-bond-qmc/scripts/review.py" intervals --input cross-section.json
python3 "$SKILL_DIR/models/convertible-bond-qmc/scripts/review.py" history --input bond-a-history.json bond-b-history.json
python3 "$SKILL_DIR/models/convertible-bond-qmc/scripts/review.py" bonds --input cross-section.json --codes 110095.SH 123216.SZ
```

- `intervals` 分别输出市价、平价区间；分界可用 `--price-breaks`、`--parity-breaks` 调整，默认见 `--help`。
- `industries` 按未舍入的价差中位数升序；`--min-count` 选择最低券数，`--limit 0` 展示全部。
- `bonds` 按未舍入的理论溢价率升序；`--codes` 可选代表券，不必只展示排名靠前的券。
- `history` 是单独的精简历史表；占比覆盖输入实际区间，近60模型日均值不足60条时留空。
  单券历史的截止日应与截面一致。
- `groups` 接收分组历史或绘图用的 `market.json`；原样使用服务端相对历史值，估值动量列为最近10个模型日均值减此前10个模型日均值，是估值变化描述，不是转债价格动量信号。
  可用 `--as-of YYYY-MM-DD` 查看截至该日的结果，表中保留实际模型日。

只插入回答当前问题需要的表格，正文解释结论；表头和单元格不加粗，不再向数值单元格附加天数、券数或说明。
溢价率、相对历史与估值动量直接在数值后显示 `%`，表头不写“百分点”；不改变返回数值的尺度。
这些是分析摘要表；完整可搜索、排序的网页表仍使用 `visualize.py`，网页也可保留自己的摘要表。
