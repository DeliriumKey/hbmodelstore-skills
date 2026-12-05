# 分析表格与离线下钻

对 `analyze.py` 的结果离线生成 Markdown 或结构化 JSON，不重取数据：

```bash
python3 "$SKILL_DIR/models/fund-brinson-attribution/scripts/review.py" summary --input analysis.json
python3 "$SKILL_DIR/models/fund-brinson-attribution/scripts/review.py" periods --input analysis.json
python3 "$SKILL_DIR/models/fund-brinson-attribution/scripts/review.py" industries --input analysis.json --segment 0 --limit 0
python3 "$SKILL_DIR/models/fund-brinson-attribution/scripts/review.py" securities --input analysis.json --segment 0 --limit 5
```

`summary` 按连续区间汇总，`periods` 保留逐期贡献；行业和持仓各列主要正负来源，
`--limit` 是每个方向的数量，`--limit 0` 展开全部，包括零贡献行业。先看全行业结构，再对重点行业用下文
`industry-securities` 展开股票；配置、选择与权重分项沿用同一分析包的完整行业表。
`--segment` 选择结果中的连续区间，从0计数。
阶段专题先按该阶段重新运行 `analyze.py --input 原始快照 --start ... --end ...`，再出表。
表格按问题选择，不默认全部展示；代码、名称、行业标准分列，百分比直接带 `%`。

## 按问题下钻

以下命令直接读取 `analysis.json`，旧快照也可使用。默认返回 Markdown，附加 `--format json`
获得完整结构化结果。`--segment` 指定一个连续区间，默认 0；子区间仍先用原始快照离线复算。

### 某项贡献在哪些阶段发生

```bash
python3 "$SKILL_DIR/models/fund-brinson-attribution/scripts/review.py" effect \
  --input analysis.json --effect fit_residual
```

默认研究主动调仓，也可传 `benchmark_bridge`、`security_selection_effect` 等归因字段。
返回各期实际收益、静态持仓收益、调仓与桥接，以及所选来源的单期贡献和对所选总区间的链接贡献；
摘要列出正负期数和绝对贡献最大的期间。占净贡献比例以区间净贡献为分母，正负抵消时可能超过100%，
净贡献为零时为空；JSON 另给占绝对贡献合计的比例。调仓期数来自 `fit_residual` 本身。

### 行业或股票的权重与贡献如何变化

```bash
python3 "$SKILL_DIR/models/fund-brinson-attribution/scripts/review.py" history \
  --input analysis.json --codes 688146.SH 603950.SH
python3 "$SKILL_DIR/models/fund-brinson-attribution/scripts/review.py" history \
  --input analysis.json --kind industry --industry 电子 --standard SW2021
```

股票使用精确代码，逐期列出归因区间、持仓基准日、期初披露权重、期初归因权重、
股票与行业收益、收益差、单期及链接选股贡献。
行业可用精确名称或代码，同样保留归因区间与持仓基准日，返回期初净值权重、
市场内组合与基准权重、收益和配置／选择贡献。
JSON 保留 `period_start`、`period_end`，并补充与 `period_start` 相同的 `holding_report_date`。
这是一套期初持仓在各归因区间的贡献追踪；实际增减仓需与对应报告日的披露持仓对照。
`--market A_SHARE` 为默认，港股用 `--market HK`；同名行业跨分类标准时用 `--standard` 明确选择。
历史沿用每期分类。无记录、未纳入归因、分类不覆盖分别标记，数值为空；已有的真实零保留。

### 指定股票之外还有多少贡献

```bash
python3 "$SKILL_DIR/models/fund-brinson-attribution/scripts/review.py" groups \
  --input analysis.json --codes 688146.SH 603950.SH 301526.SZ
```

在选定市场中，将已纳入归因的股票分为所选组与其余组，并列出全部股票供核对。
逐期返回归因区间、持仓基准日、期初归因权重、正负选股贡献和合计；区间汇总使用同一组链接系数，两组合计等于该市场全体股票贡献。
每期静态股票篮子收益和同权重行业篮子收益，分别以该组归因权重归一；零权重或权重缺失时归一收益为空。
归一收益只描述该期股票篮子，区间摘要只汇总链接贡献与各期期初归因权重的平均值。未纳入归因的记录另存于 JSON 的
`excluded_records`，不混入所选或其余组。

### 行业内哪些持仓形成了回报

```bash
python3 "$SKILL_DIR/models/fund-brinson-attribution/scripts/review.py" industry-securities \
  --input analysis.json --industry 建筑材料 --standard SW2021 --market A_HK --format json
```

这个视图承接行业讨论，列出股票代码、股票名称、平均权重、持仓拟合收益贡献和选股贡献，并给出行业持仓合计。
代码与名称各占一列；合计及“其他持仓”的代码列留空，名称列保留汇总名称。
`--market A_HK` 使用已合并两地行业的快照；未合并时分别查询 `A_SHARE`、`HK`。一级、二级行业沿用输入快照的分类层级。
每只股票按各期所属行业计入，A股与港股代码分别保留，两地选股继续使用各自市场的行业基准。

平均权重是已纳入归因的各期期初披露净值权重之和除以区间全部期数，未持有的期间计零，
并非每日仓位平均。JSON同时保留归因权重；单期贡献由归因权重计算，两个权重的关系见[字段说明](fields.md)。
默认按平均权重降序保留12只股票，其余汇总为“其他持仓”；`--top 0`展示全部。
完整股票、逐期记录与未纳入归因记录始终保留在JSON中，未纳入记录不填成零贡献。

两类贡献回答不同问题：持仓拟合收益贡献衡量这些期初持仓对静态拟合组合回报的贡献，
各期贡献乘该期期初的拟合组合累计净值后相加；全体资产采用这一关系可还原拟合组合区间收益。
选股贡献衡量相对当地同行业基准的差异，沿用原Brinson的Carino链接系数，与行业选股合计核对。
两列分别闭合，不直接相减推导配置贡献。真实基金收益与静态拟合收益的差异仍留在原有归因框架内。

工具逐期核对股票与行业的两类贡献，再核对跨期选股合计；分类切换缺口、身份不匹配或缺少必要数值时返回错误。
JSON中的`rows`是完整明细，`display_rows`是主要持仓、其他与合计组成的展示表，可供面板、报告直接适配。
