# 统一取数

所有模型由 Skill 脚本直接调用 HTTP API。能力清单的 `data_queries` 给出路径，参数使用 HTTP
名称，例如 `date`；MCP 只查文档与接口说明。已有模型专用脚本继续使用，通用入口是
`scripts/query.py`。不需要先发现或转换 MCP 数据工具。

```bash
python3 "$SKILL_DIR/scripts/query.py" /models
python3 "$SKILL_DIR/scripts/query.py" /models/convertible-bond-qmc/dates --output dates.json
python3 "$SKILL_DIR/scripts/query.py" /models/convertible-bond-qmc/cross-section \
  --param date=2026-11-12 --param limit=500 --all --output cross-section.json
```

`--param key=value` 可重复；数组参数重复同一键。`--all` 合并 offset 分页；按 `next_start`
续取的时序使用对应模型专用脚本。完整响应直接保存为 JSON，原精度、空值和模型元数据不变。
不传 `--output` 时打印 JSON。方法定义不明确时，用文档 MCP 的 `search_docs` / `get_api`
读取 HTTP 契约，不增加另一层取数工具。

服务地址来自包内 `service.json`，没有配置时使用公开 API。任务级覆盖使用
`HBMODELSTORE_API_ORIGIN`，文档服务单独使用 `HBMODELSTORE_DOCS_ORIGIN`。
接口返回完整字段时直接使用，不读取 Excel，也不因真实空值另行触发 Wind。

## 在自己的 Python 项目中使用

将 `scripts/hbmodelstore_client/` 整个目录复制到项目中，与调用脚本放在一起，就能直接导入。
HTTP 查询和读取已保存的 Excel 使用 Python 3.11+ 标准库，不需要安装本项目的 pip 包，
也不需要设置 Skill 路径。

```text
my_project/
  hbmodelstore_client/
  analysis.py
  market.xlsx
```

`analysis.py` 中直接指定服务地址和本地文件：

```python
from hbmodelstore_client import query_data

data = query_data(
    "/models/convertible-bond-qmc/cross-section",
    {"date": "2026-11-13", "limit": 500},
    api_origin="https://api.delirium.com.cn",
    all_pages=True,
    market_workbook="market.xlsx",
)

for row in data["rows"]:
    print(row["bond_code"], row["theoretical_price"], row["market_price"])
```

`api_origin` 填实际使用的服务地址；参数按每次调用传入，不修改进程环境变量。
API 已提供完整字段时直接返回，省略的原始字段才从 Excel 补齐。
只需要模型结果时，不传工作簿，改用 `model_only=True`：

```python
data = query_data(
    "/models/convertible-bond-qmc/cross-section",
    {"date": "2026-11-13", "limit": 500},
    api_origin="https://api.delirium.com.cn",
    all_pages=True,
    model_only=True,
)
```

`model_only` 是客户端的本地开关，不是 HTTP 查询参数；它跳过 Excel 补齐，
不会要求 API 多返回或少返回字段。返回内容仍由所连接服务的接口决定。

已有文件也可直接调用同一方法：

```python
data = query_data(
    "/models/fund-brinson-attribution/period",
    input_path="period-model.json",
    market_workbook="fund-inputs.xlsx",
)
```

这段只读取本地文件，不调用 API 或 Wind。工作簿格式见下文对应模型章节。
旧的 `scripts/query.py` 和模型专用命令继续可用，与导入调用共用同一份实现。
更新客户项目时整体替换 `hbmodelstore_client/` 目录，不单独复制某个模块文件。

## 复用已有文件

已有 API JSON 和保存好的 Excel 时，用 `--input` 直接补齐，整个过程在本地完成：

```bash
python3 "$SKILL_DIR/scripts/query.py" /models/fund-brinson-attribution/period \
  --input period-model.json --input-workbook fund-inputs.xlsx --output period.json
```

路径选原 JSON 对应的接口，同样适用于久期、含权基金、转债和打新。此模式不请求 API，
也不启动 Wind；只处理文件中已有的记录，未匹配项留空。只用模型结果时传 `--model-only`，
已补齐的 JSON 可直接交给原绘图脚本。输出另存，不覆盖输入文件。
`--input` 不与 `--param`、`--all` 合用；缺少查询筛选记录的转债截面不据此重新划分全市场五分组。

## 转债行情

接口省略行情字段时，`query_data()` 从本地 Excel 补充市场全价、平价和纯债价值；
输出仍能交给原来的分析表和交互页脚本。

Windows 已登录 Wind Excel 时，上面的截面命令会自动通过通用 WSS 接口取同日行情。
其他系统或已有 Excel 时传入保存后的文件：

```bash
python3 "$SKILL_DIR/scripts/query.py" /models/convertible-bond-qmc/cross-section \
  --param date=2026-11-12 --param limit=500 --all \
  --market-workbook market.xlsx --output cross-section.json
python3 "$SKILL_DIR/models/convertible-bond-qmc/scripts/visualize.py" \
  --input cross-section.json --output pricing.html
```

工作表名为 `行情数据`，第一行是 `证券代码、数据日期、市场全价、平价、纯债价值`，第二行起
为数据。读取已保存的结果，不把未刷新的公式当成数值。按完整代码与模型日连接，Excel
只覆盖部分券时，其他行的行情留空；不把这部分券重新分成全市场 Q1–Q5。
API 发布的理论价、理论溢价率和价差保留原值，Excel 不覆盖模型输出。

个券历史也使用同一入口；Windows 自动通过 WSD 读取对应历史行情，已有 Excel 仍使用
`--market-workbook`，同一工作表可包含多个代码和日期：

```bash
python3 "$SKILL_DIR/scripts/query.py" /models/convertible-bond-qmc/history \
  --param bond_code=110077.SH --param start=2026-01-01 --param end=2026-11-12 \
  --market-workbook history.xlsx --output bond-history.json
```

只查模型结果可加 `--model-only`，此时无需 Excel。历史行情按代码和日期逐条匹配，缺失日期留空；
API 的模型日期和估值结果保持原样。

其他 WSS、WSD、WSET 需求使用[通用 Wind Excel](wind-excel.md)，无需为每个数据维度重写采集器。

## 打新数据

同一个 `query_data()` 入口也支持 `/models/new-issue-return/hs`、`bse`、`reits`。
API 保留发行标识及原公式的收益测算项；发行价、首日价格、配售率和数量上限由本地 Excel 补齐。
Windows 上自动使用通用 WSS 适配器；已有文件时使用 `--market-workbook`。
按完整证券代码、申购日和上市日匹配，不用最新行情替代首发数据。

```bash
python3 "$SKILL_DIR/models/new-issue-return/scripts/query.py" \
  --start 2026-01-01 --end 2026-10-31 --market-workbook issues.xlsx --output issues.json
```

工作表名为 `发行数据`，第一行使用业务字段名，第二行起为数据。字段与 WSS 映射由
`hbmodelstore_client/issue_inputs.py` 维护，`HEADERS` 给出表头；缺失值保留为空。文件可包含三个市场，
`market` 分别为 `hs`、`bse`、`reits`。Windows 取到的记录可用通用适配器的
`save_records(..., columns=HEADERS, sheet_name="发行数据")` 保存供其他 Agent 使用。

`--model-only` 可直接取得公开测算项并生成收益图；此时配售率原列为模糊占位。
需要完整发行表或原始字段分析时使用 Excel，补齐后沿用原来的分析与绘图命令。

## 基金披露与持仓

接口未提供的单基金披露久期、含权模型披露转债仓位、Brinson 股票与转债披露权重、股票收益，由
`query_data()` 统一补齐。Windows 上使用已登录的 Wind Excel；已有文件时传
`--input-workbook fund-inputs.xlsx`，或设置 `HBMODELSTORE_INPUT_WORKBOOK`。
模型专用查询、单期绘图和跨期分析脚本沿用这一入口。

工作表名为 `基金披露`，第一行表头为
`fund_code, report_date, security_code, field, value`。基金代码保留 `.OF` 和历史 `!1` 等后缀；
Brinson 使用响应的 `input_fund_code` 和 `period_start`，不是期末日期。基金级字段的
`security_code` 留空，逐券持仓使用完整证券代码。

| field | Wind 来源 | value 单位 |
| --- | --- | --- |
| `disclosed_duration` | WSS `risk_durationupdate` | 年 |
| `cb_weight_percent` | WSS `prt_convertiblebondtonav` | 百分数，例如 `2.5` 表示 2.5% |
| `portfolio_nav_weight` | WSET `allfundhelddetail`，`proportiontonetvalue` | 占基金净值的小数比例 |
| `input_nav_weight` | WSET `bondhelddetails`，`fundnet` | 占基金净值的小数比例 |
| `security_return` | WSD 后复权 `close`；港股结合 `HKDCNY.EX` 换算人民币 | 区间收益的小数比例，例如 `-0.1` 表示 -10% |

股票收益记录另加 `period_end` 列，与 `report_date` 一起指定完整区间；其余字段无需此列，
旧披露表继续可读。保存含股票收益的表时使用 `RETURN_HEADERS`。脚本沿用模型的上海交易日
端点、后复权价格和人民币计价，先取端点附近报价，期末无报价时只为缺失证券补查区间末次报价。
同次请求按证券与日期去重；收益缺失保持为空，不从归因贡献反算。

脚本完成 Wind 单位转换和同券多条记录汇总，不覆盖模型估计、归因权重或贡献。
`--model-only` 只取模型结果，可直接分析和绘图；披露值与股票收益未补齐时，网页与 HTML 保留原列占位。
保存的 Excel 用通用适配器 `save_records(..., columns=HEADERS, sheet_name="基金披露")`，
`HEADERS` 和字段映射维护在 `hbmodelstore_client/fund_inputs.py`。
