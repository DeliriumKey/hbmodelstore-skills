# 查询字段字典

本文件说明当前公开 API 的返回字段，不公开物理表、运行表、发布指针和模型内部诊断。

## 当前可查询基金搜索

| 字段 | 含义 |
| --- | --- |
| `rows[].fund_code` | 最近模型日在近两年内的初始基金代码 |
| `rows[].fund_name` | 对应基金简称，源数据缺失时可为 `null` |
| `has_more` | 当前页之后是否仍有候选 |
| `next_offset` | 下一页偏移量；没有下一页时为 `null` |

## 修正久期截面

| 字段 | 含义 |
| --- | --- |
| `model_date` | 查询目标模型日期；未指定日期且无已发布数据时为 `null` |
| `rows` | 目标日期的全部有效基金结果 |
| `rows[].fund_code` | 基金代码，统一为六位代码加大写 `.OF` 后缀 |
| `rows[].fund_name` | 基金简称，源数据缺失时可为 `null` |
| `rows[].estimated_modified_duration` | 估算修正久期，单位为年 |

## 基金修正久期历史

模型脚本将一个或多个服务端响应合并到 `data.series`；每个 `series[]` 元素包含以下字段：

| 字段 | 含义 |
| --- | --- |
| `fund_code` | 规范化基金代码，统一带大写 `.OF` 后缀 |
| `fund_name` | 查询区间内最后一个非空基金简称；没有结果时为 `null` |
| `points` | 按模型日期升序排列的历史点 |
| `points[].model_date` | 模型估计对应的交易日 |
| `points[].estimated_modified_duration` | 估算修正久期，单位为年 |

历史接口默认只返回修正久期。重复传入 `fields` 参数可选择下列附加字段；未选择的字段不出现在
响应中，选择后没有有效值的字段返回 `null`。

| 可选字段 | 含义 |
| --- | --- |
| `sample_type` | 当日模型分支：利率债基金或信用债基金 |
| `beta_0`、`beta_1`、`beta_3`、`beta_10`、`beta_30` | 30 日正式模型在 0Y、1Y、3Y、10Y、30Y 的期限暴露 |
| `gamma_policy` | 政策性金融债利差因子暴露 |
| `gamma_secondary` | 二级资本债曲线代理的银行资本债相关利差暴露 |
| `gamma_high_grade_credit` | AAA中短期票据曲线代理的高评级信用利差暴露 |
| `gamma_low_grade_credit` | AA＋中短期票据曲线代理的较低评级信用利差暴露 |

## 基金历史披露久期

披露久期接口仅返回进入本模型样本的基金，观测频率为半年报和年报。

| 字段 | 含义 |
| --- | --- |
| `fund_code` | 规范化基金代码，统一带大写 `.OF` 后缀 |
| `fund_name` | 查询区间内最后一个非空基金简称；没有结果时为 `null` |
| `points[].report_date` | 披露久期所属的半年末或年末报告期 |
| `points[].available_date` | 按保守规则可使用该披露值的日期，避免前视 |
| `points[].sample_type` | 该报告期的利率债基金或信用债基金模型分支 |
| `points[].disclosed_duration` | 报告披露的组合久期，单位为年 |
| `points[].anomaly_flag` | 是否为达到 20 年及以上的异常披露值 |

## 分组修正久期中位数历史

| 字段 | 含义 |
| --- | --- |
| `start`、`end` | 实际查询日期闭区间 |
| `breakdown` | 分组口径：基金二级分类、持仓资产类型或两者的交叉分类 |
| `series[].series_key` | 七个细项之一的稳定标识 |
| `series[].sample_type` | 利率债基金或信用债基金；按基金二级分类查询时为 `null` |
| `series[].fund_invest_type` | 中长期纯债型基金或短期纯债型基金；按持仓资产类型查询时为 `null` |
| `series[].points[].model_date` | 中位数对应的模型日期 |
| `series[].points[].fund_count` | 当日参与计算的有效基金数量 |
| `series[].points[].q25_modified_duration` | 当日等权截面修正久期第25分位数，单位为年 |
| `series[].points[].median_modified_duration` | 当日等权截面修正久期中位数，单位为年 |
| `series[].points[].q75_modified_duration` | 当日等权截面修正久期第75分位数，单位为年 |
| `series[].points[].iqr_modified_duration` | 当日修正久期四分位距，等于第75分位数减去第25分位数，单位为年 |
| `series[].disclosed_points[].report_date` | 披露中位数所属的半年末或年末报告期 |
| `series[].disclosed_points[].available_date` | 按保守规则可使用该披露中位数的日期 |
| `series[].disclosed_points[].fund_count` | 当期参与披露中位数计算的基金数量 |
| `series[].disclosed_points[].median_disclosed_duration` | 当期报告披露久期中位数，单位为年 |

## Alpha 历史与截面

Alpha 覆盖短期纯债型基金（含定开）和中长期纯债型基金（剔除定开），各自区分信用债和利率债。

历史接口在顶层返回基金身份与正式合约信息，截面接口在顶层返回目标模型日期与正式合约
信息。两者的基金结果共享以下字段：

| 字段 | 含义 |
| --- | --- |
| `alpha_model_version` | 当前发布的 Alpha 模型版本 |
| `score_version` | 排名与正式生产得分的合约版本；不代表客户端自定义混合权重 |
| `method_id` | 240 日 Alpha 估计方法标识 |
| `fund_code` | 基金代码，统一带大写 `.OF` 后缀 |
| `fund_name` | 基金简称，源数据缺失时可为 `null` |
| `model_date` | Alpha 信号对应的模型日期 |
| `sample_type` | Alpha 模型分支：利率债基金或信用债基金 |
| `fund_invest_type` | 基金二级分类 |
| `source_report_date` | 当日样本分类所依据的报告期 |
| `alpha_daily` | 240 日模型估计的日频毛 Alpha |
| `alpha_annualized` | 240 日模型估计的年化毛 Alpha |
| `recent_residual_mean_60` | 冻结长期风险暴露后，近 60 日残差的日均值 |
| `implied_macaulay_duration` | 用于分层的隐含麦考利久期，单位为年 |
| `duration_bucket` | 同二级分类、同分支内按久期形成的五分位组，取值为 1 至 5 |
| `alpha_rank` | 同二级分类、同分支、同久期组内的 240 日 Alpha 百分位排名 |
| `recent_state_rank` | 同二级分类、同分支、同久期组内的近 60 日状态百分位排名 |
| `n_obs` | 240 日估计窗口内的有效收益观测数 |

Alpha 历史与截面均包含以下长期模型利差暴露，截面还提供同组分位：

| 字段 | 含义 |
| --- | --- |
| `gamma_policy` | 政策性金融债利差暴露 |
| `gamma_secondary` | 二级资本债曲线代理的银行资本债相关利差暴露 |
| `gamma_cpnote` | AAA中短期票据曲线代理的高评级信用利差暴露 |
| `gamma_rating_aa_plus` | AA＋中短期票据曲线代理的较低评级信用利差暴露 |

截面返回 `gamma_policy_percentile`、`gamma_secondary_percentile`、`gamma_cpnote_percentile`、
`gamma_rating_aa_plus_percentile`，分别对应上述四类暴露。分位在同模型日、同二级分类、同分支、同久期组内计算，
按非空样本的升序平均名次除以有效样本数，范围为0—1；并列取平均名次，零值参与，空值返回 `null`。
单个有效样本分位为1；全组同值时分位为 `(n + 1) / (2n)`。
分位越高代表该类利差暴露越强，不代表业绩更好或实际持仓比例更高。历史接口不返回这些分位。

当命令显式传入 `--alpha-weight` 时，查询脚本会在 API 响应之外增加
`derived_score_weights`，并为每个基金增加 `combined_score`。其计算为
`alpha_weight × alpha_rank + (1 - alpha_weight) × recent_state_rank`。这是客户端派生字段，
不是服务端正式模型结果。

空 `rows`、`points` 或 `series` 表示指定条件下没有当前发布结果，不表示久期为零。精确响应
结构以生成的 OpenAPI/API Reference 为准。

## 因子的投资含义

以下解释由久期与 Alpha 分析共用。模型用少数代表性曲线刻画基金净值中的共同风险。
字段和图例中的因子名称标识构建所用曲线；解释基金时，按其代表的经济风险理解，
实际资产类别可以比代理曲线覆盖的券种更广。

| 因子 | 构建依据 | 如何解释 |
| --- | --- | --- |
| 国债期限 | 不同期限国债的节点收益代理 | 各类债券共同承担的利率风险，判断敏感性集中在短端、中端还是长端。 |
| 政金债利差 | 国开债与国债的节点收益代理之差 | 以国开债曲线代表政策性金融债相对国债的利差风险。 |
| 二级资本债利差 | AAA－二级资本债与国债的节点收益代理之差 | 银行资本债相关利差风险，可共同反映二级资本债与银行永续债的波动。 |
| 高评级信用利差 | AAA中短期票据与国债的节点收益代理之差 | 高评级信用资产的共同利差风险，可来自产业债、城投债等资产，包含信用与流动性等定价影响。 |
| 较低评级信用利差 | AA＋中短期票据与国债的节点收益代理之差 | 相对AAA更低评级信用资产的共同利差风险，同样可能来自产业债、城投债等资产。 |

模型未单设银行永续债或城投债因子，不分别估计这些细分类别的独立暴露。
因子系数描述净值对代理风险的敏感性；二级资本债与永续债、产业债与城投债的具体配置及增减持，
由持仓材料进一步识别。正文据此讨论银行资本债相关风险、信用利差风险及其变化。

AA＋因子扣除的是国债而非AAA，不能全部解释为独立的信用下沉溢价；“较低评级”是模型内的相对称呼。
利差强度与期限权重相乘后进入收益拟合，判断风险增减要结合两者，不能仅凭利差系数上升就断言总风险增加。
利率债分支只使用政金债利差因子，其余因子未启用不代表相应风险为零。
