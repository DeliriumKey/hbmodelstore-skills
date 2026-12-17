# 分析所需字段映射

这里维护接口到分析的映射，不替代网页模型方法。数值通常以十进制字符串返回；收益为小数，
正文、表格和图表中的收益率、收益差与归因贡献均乘 100，每个数值后直接附 `%`。
例如 0.018 的算术差写“收益差 1.80%”，不改成相对增长率。`null` 不等于 0。

## 归因区间与持仓基准日

`period_start` 与 `period_end` 标识收益归因区间；其中 `period_start` 也是持仓基准日，
对应期初完整披露持仓。`period_end` 标识这套期初持仓的收益计算到哪一天。
分析脚本在单期明细和权重追踪结果中补充 `holding_report_date = period_start`，
旧快照没有该字段时按 `period_start` 读取，原始日期和权重字段保持不变。

同一行的期初披露权重、期初归因权重和区间收益描述的是“以这份持仓参与这一段涨跌”。
研究实际增减仓时，另取相应报告日的完整披露持仓，并按持仓基准日对齐；
期末实际持仓来自该日披露，不从本期归因权重或静态持有后的权重推定。
日期与标准化方法通过 `get_doc` 阅读模型构建中的“三个不同的报告日期”和“基金股票持仓的标准化”。

## 基金层：只加同一层不重叠的贡献

| 字段 | 分析含义 / 使用方式 |
| --- | --- |
| `fund_return / benchmark_return / fitted_portfolio_return` | 实际、官方复合基准、持仓拟合的半年收益 |
| `active_return` | 实际减基准的算术差，不是净值比值 |
| `market_allocation_effect` | **四资产配置合计**，已包括转债与纯债配置 |
| `industry_allocation_effect / security_selection_effect` | 股票市场内行业配置 / 股票选择合计 |
| `convertible_bond_industry_allocation_effect` | 转债正股行业配置 |
| `convertible_bond_stock_selection_contribution` | 转债正股选择；注意不是下方 `selection_effect` |
| `convertible_bond_other_excess_effect` | 转债其他超额 |
| `index_residual_effect` | A股、港股的补差权重乘公布指数与成分篮子的收益差，独立列示，不计入选股贡献 |
| `residual_effect` | 最终残差 = `fit_residual + benchmark_bridge` |

以上四资产配置、股票两项、转债三项、指数补差和最终残差共 **8 项**闭合到 `active_return`。

有效证券使用披露原权重，各资产披露仓位与有效证券权重之差使用对应大类指数，差额保留正负号。
股票缺少收益或转债缺少完整收益路径时，其权重进入大类指数补差，不生成虚构持仓。
转债指数补差本身不产生相对转债指数的选券超额；A股、港股公布指数与行业成分篮子的差异单列
`index_residual_effect`。它随组合补差权重变化；`benchmark_bridge` 随基准权重变化，两者不混用。

- `convertible_bond_allocation_effect / pure_bond_allocation_effect` 是配置合计的子项，不额外加。
- `convertible_bond_selection_effect` 是转债行业、正股选择、其他超额的**合计**，不能再与三项相加。
- `hk_selection_effect` 是股票选择的子项，不重复加。
- `allocation_effect / selection_effect` 是兼容合计：前者包括四资产和股票行业配置，后者包括
  股票与转债选择；不能与上表分项重复相加。
- `fit_residual = fund_return - fitted_portfolio_return`；`benchmark_bridge` 是成分篮子相对官方
  指数的差额。展示诊断时可拆，但不得连同 `residual_effect` 三项一起加。

## 明细层

- `markets`：四资产的权重、收益、配置/行业/选择/其他和 `active_contribution`。
  转债行的 `allocation_effect / industry_allocation_effect / selection_effect / other_effect`
  分别是仓位配置、正股行业配置、正股选择、其他超额；不要与基金层的同名合计混用。
- `industries`：按 `market_code + industry_standard + industry_code` 识别，`active_contribution`
  是股票行业配置与选择之和。不要把市场内权重当作占基金净值的权重。
- `securities`：`excess_selection_contribution` 是股票选择明细；被排除持仓保留原因，不填成零。
- `convertible_bonds`：逐券 `industry_allocation_contribution + stock_selection_contribution +
  other_excess_contribution` 对应转债三项超额。资产配置项不在逐券三项中。
  原始权重、归因权重、β、正股和终止续接字段原样保留；不对 β 跨期平均。
  `industry_linked_contribution / bond_component_contribution / convertible_bond_specific_contribution`
  是兼容的绝对贡献诊断，不能混入上述超额分解。

不同层次是同一笔收益的展开，不能相互叠加。`actual_return_contribution` 是绝对收益贡献，
不能当作相对基准的贡献加入上述 8 项。未披露语义的额外字段不凭名称作解释。

## 跨期派生字段

- `segments[].residual_breakdown` 单列已链接的 `fit_residual`（主动调仓）和
  `benchmark_bridge`（基准桥接），两者合计为残差。
  `effect_stability` 为这两项各自统计正、负、零贡献期数；原 `residual_effect` 的统计仍指含桥接的最终残差。
- 行业：`average_portfolio_weight / average_benchmark_weight` 的分母依 `weight_basis`：
  原市场视图为市场内权重，A/H合并视图为基金净值权重，再对相应半年期取平均；
  `linked_allocation_contribution / linked_selection_contribution` 分别为链接后的
  配置与选择贡献，两者之和为 `linked_contribution`。
- 股票：按 `market_code + security_code` 合并；`industry_name / industry_standard /
  industry_code` 取区间内最新披露分类，`industry_period_end` 记录该分类所属报告期。
  `cumulative_holding_weight` 为各期期初披露权重之和，`average_period_holding_weight` 除以全部
  半年期数；`average_holding_period_weight` 除以纳入归因的持有期数。
  `observed_periods / total_periods` 分别记录持有期数和全部半年期数。原始各期明细保留各期行业。

## 仓位与覆盖

- `*_portfolio_weight / *_benchmark_weight`：期初实际与上一半年末基准仓位，杠杆下可超过 100%。
- `holdings_coverage_ratio / industry_mapping_coverage_ratio` 及转债覆盖字段：检查输入覆盖程度。
  `quality_status=passed` 不是拟合优度评分，更不证明残差很小。

## 下钻对照口径

行业相对权重比较 `portfolio_market_weight` 与 `benchmark_market_weight`，
不能用占基金净值的 `portfolio_nav_weight` 减市场内基准权重。
行业对照保留组合与基准收益及配置、选择贡献；原市场明细分别计算，
选用A/H合并时汇总同一行业，解释计算因素时仍回到各市场明细。
股票只汇总 `included_in_attribution=true` 且非空的记录，保留归因权重、股票收益、
`comparison_return`、绝对贡献及选择贡献。未披露或未纳入不填零。

股票明细的权重使用分析结果或下钻输出中的明确名称：

| 分析字段 | 股票 API 原字段 | 含义 |
| --- | --- | --- |
| `holding_nav_weight` | `portfolio_nav_weight` | 期初披露权重：持仓基准日披露的持仓占基金净值比例 |
| `attribution_nav_weight` | `portfolio_market_weight` | 期初归因权重：将同一份期初持仓按模型标准化后，用于计算区间贡献的占基金净值比例 |

个股选择贡献 = `attribution_nav_weight × (security_return − comparison_return)`。
股票 API 的 `portfolio_market_weight` 是历史命名，含义与行业明细的同名字段不同；
行业层该字段仍为市场内权重。分析脚本给股票补充上述别名，保留原字段；缺少归因权重时返回空值，
披露权重不替代归因权重。转债已有的 `attribution_nav_weight` 沿用原口径。
转债市场层的 `selection_effect` 是正股选择，基金层的 `convertible_bond_selection_effect`
却是行业、正股选择、其他超额三项合计；分解直接展示这三项及仓位配置，不再加重复中间层。
纯债用指数代理；其选择项为零是模型设定。拟合较好或闭合误差小不证明选股能力或持仓完整。

## 行业配置与选择的计算关系

以下是单期、单一市场内的股票行业明细，权重均使用模型归因口径：

- `W`：该市场的基金净值权重，取市场行 `portfolio_weight`。
- `w`、`b`：行业在该市场内的组合、基准权重，取行业行
  `portfolio_market_weight`、`benchmark_market_weight`。
- `rP`、`rB`：组合行业、当地基准行业收益，取
  `portfolio_industry_return`、`benchmark_industry_return`。
- `rM`：所在市场基准收益，取市场行 `benchmark_return`。

行业配置贡献为 `W × (w − b) × (rB − rM)`；选择贡献为 `W × w × (rP − rB)`。
行业行 `portfolio_nav_weight = W × w`，不要把净值权重再次乘 `W`。
缺少有效行业基准样本时，不把占位零值解释成真实行业收益。

A/H合并后的配置与选择分别是两地效应之和，不能将合并展示的权重和平均收益
代入上述公式重新解释成一个统一市场。跨期解释先按期定位上述因素，再使用已有链接贡献衡量总分量。
