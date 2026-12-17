# 行业转换与归因

查看跨年份或 A 股、港股合计的行业集中度，使用 `industry-holdings`。接口直接读取
股票行业模型已发布的期初报告日快照，保留各股票的原市场、原行业和转换状态。

先用 `history` 确认基金与可用半年期，再查询该期的期初持仓。`period_end` 是 Brinson
区间终点，分类日期是返回的 `classification_report_date`，即区间起点的自然报告期末。

```bash
python scripts/query.py industry-holdings --fund-code 001323.OF --period-end 2021-06-30 \
  --industry-level 3 --merge-hk --model-only
```

脚本位于本模型的 `scripts/`。默认采用统一一级行业，A 股与港股分别归因。
`--industry-level 1|2|3` 可分别查看一、二、三级行业；`--merge-hk` 将同一统一行业的两地股票汇总展示。
显式使用 `--no-merge-to-2021` 或 `merge_to_2021=false` 可按期初原始申万分类查看（`2021-12-31` 前使用申万 2014，此后使用申万 2021）。
原始分类没有三级时显示未分类，保留对应金额和权重。

行业汇总与贡献由接口直接返回，`--model-only` 足够用于行业图。需要展开逐券披露权重时，
改传 `--input-workbook fund-inputs.xlsx`；已有 JSON 和 Excel 可用
[统一入口离线补齐](../../../references/data-access.md#复用已有文件)。

`portfolio_nav_weight` 是模型期初持仓占基金净值的权重；`actual_return_contribution`
汇总既有逐股收益贡献。此接口用于持仓分类、集中度与持仓贡献分布，未重新计算行业配置和
行业内选股效应。收益归因使用同样支持 `industry_level`、`merge_to_2021`、`merge_hk` 的 `period` / `periods`。
模型将基金股票与各自市场的基准成分同时重新分类，重算配置与选择贡献；开启 A/HK 合并后，
先按各自市场基准完成归因，再汇总同一行业。`history` 和归因明细接口使用相同选项，跨期分析
再链接这些单期结果。两地市场基准、基金收益和基准收益保持不变。

行业归因明细的 `classification.weight_basis` 区分权重口径：默认 `market` 为市场内比例，
合并后 `nav` 为净值比例，不能将 A 股和港股的市场内比例直接相加。归因权重沿用原结果的
覆盖调整；持仓集中度仍展示披露权重。

无法归类或缺少行业的股票保留在未分类组，明细继续保留。
早期港股缺同期数据时沿用 2017-12-31 代理，具体见 `classification_date` 和 `decision_basis`。
基准没有同业成分时，持仓保留本级行业，使用同市场最近有成分的上级行业收益；
再无可用上级时回退到本市场成分篮子收益。`comparison_code` 与 `benchmark_level` 给出
实际比较代码和层级，`0` 表示整个市场；未命中的行业基准权重和成分数仍为 0。
转债正股按同一规则比较。
按 `grouping_key` 分组，不用同名行业字符串强行合并。空收益贡献仍为空，不当作零。

## 两地同行业收益比较

合并后的行业收益是汇总展示值。需要比较两地同行业表现时，另取同一期、同一级别、
`merge_to_2021=true`、`merge_hk=false` 的行业归因明细，保留两地各自的
`benchmark_industry_return`。用下方的 `industry-mapping --table market` 取得两地行业代码对应关系，
按同一映射版本匹配；不从合并行业的平均收益倒推，也不用名称字符串匹配。
Wind行业代码可能保留`.0`尾缀，匹配时只去掉这一字符串尾缀，不转浮点数。
两地都有有效基准成分时计算“港股减A股收益差”；基金仓位对应的影响另用港股行业
`portfolio_nav_weight` 加权。缺少一侧基准成分的行业不进入该项比较，并保留未比较的持仓权重。
这里的行业样本是模型两地市场基准的行业成分，收益均为人民币口径，
包含成分结构与汇率影响；不是全部上市公司的行业指数，也不是同一公司A/H股价差。
解释与跨期处理见[合并行业后的研究](../analysis/return-source-review.md#合并行业后的研究)。

## 行业权重绘图

行业汇总保留原市场的权重拆分，可同时查看行业总集中度与两地持仓构成。
使用返回的完整 `industries` 调用 `assets/industry-holdings.mjs` 中的
`industryHoldingsOption(rows, { dark })` 或 `renderIndustryHoldingsChart({ echarts, root, rows, dark })`。
绘图单元按行业总权重取前十，A 股用红色、港股用蓝色堆叠，其他市场用灰色；
未合并的行业仍各占一行，保留港股名称后的 `（SW港股）`。网页与独立 HTML 共用此入口。
字段定义以接口文档为准，无需从个股明细重新汇总。

## 查转换依据

历史行业转换表和 A 股、港股行业对应表均来自股票行业模型。Brinson 接口按已发布归因结果对应的版本提供这两张表，无需自行建立映射。

```bash
python scripts/query.py industry-mapping --table history --stock-code 000001.SZ --report-date 2020-12-31
python scripts/query.py industry-mapping --table market
```

`history` 的粒度是市场、股票、报告期，包含原始及目标一至三级行业；`market` 是申万
2021 一至三级行业对应表，包含统一代码及已验证的 A 股、港股 Wind 代码（支持 `--industry-level 1|2|3` 筛选）。下一页使用
`next_offset`；`mapping_version` 与原始文件校验值用于核对版本。

公开接口为 `GET /models/fund-brinson-attribution/industry-holdings` 与
`GET /models/fund-brinson-attribution/industry-mapping`。分类尚未同步的报告期返回错误，
不能将其解释为无行业持仓。
