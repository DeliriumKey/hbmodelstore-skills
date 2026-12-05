# 行业转换与归因

查看跨年份或 A 股、港股合计的行业集中度，使用 `industry-holdings`。接口直接读取
hbdatahubx 已生成的报告期末分类，保留各股票的原市场、原行业和转换状态。

先用 `history` 确认基金与可用半年期，再查询该期的期初持仓。`period_end` 是 Brinson
区间终点，分类日期是返回的 `classification_report_date`，即区间起点的自然报告期末。

```bash
python scripts/query.py industry-holdings --fund-code 001323.OF --period-end 2021-06-30 \
  --industry-level 2 --merge-to-2021 --merge-hk --model-only
```

脚本位于本模型的 `scripts/`。省略两个开关时，保留历史行业版本，A 股、港股分开。
`--merge-to-2021` 将已审定的历史申万 2014 分类转为申万 2021；`--merge-hk` 将同一
申万 2021 行业的两地股票汇总。只开后者不会自动转换申万 2014。一级、二级均可查询。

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

历史转换未覆盖或原始分类冲突时，保留原分类；无源分类的股票也保留在明细中。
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

两张表由 hbdatahubx 维护，模型库同步同一版本，无需使用者另建映射。

```bash
python scripts/query.py industry-mapping --table history --stock-code 000001.SZ --report-date 2020-12-31
python scripts/query.py industry-mapping --table market
```

`history` 的粒度是市场、股票、报告期，包含原一二级与目标一二级行业；`market` 是申万
2021 一二级行业对应表，包含统一代码及已验证的 A 股、港股 Wind 代码。下一页使用
`next_offset`；`mapping_version` 与原始文件校验值用于核对版本。

公开接口为 `GET /models/fund-brinson-attribution/industry-holdings` 与
`GET /models/fund-brinson-attribution/industry-mapping`。分类尚未同步的报告期返回错误，
不能将其解释为无行业持仓。
