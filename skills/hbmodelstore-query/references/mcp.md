# MCP 使用说明

服务名 `hbmodelstore`，Streamable HTTP 地址：`https://api.delirium.com.cn/mcp`。
本 Skill 使用 `hbmodelstore` MCP 下的工具；同时连接多个服务时，按服务名选择，不混用同名工具。
公开只读，无 API Key。连接的是远程服务，不在客户电脑启动 MCP Server，不安装本项目后端。

开发验收若任务提供了测试 API/MCP 地址，使用该连接测试候选能力，不混用公网数据入口；
保持全局配置与发行包的默认地址不变。支持 `HBMODELSTORE_API_ORIGIN` 的取数脚本可由任务环境切换服务。

## 安装与检查

安装 Skill 与连接 MCP 是两件事。`agents/openai.yaml` 已声明依赖；部分 Harness 会据此引导连接，
不保证每种客户端都自动配置。用户要求安装这套能力时，先看当前工具是否已经可用，再使用当前
Harness 的原生 MCP 设置添加这一个服务；保留其他配置，不关闭审批或信任提示。

Codex CLI 可使用：

```bash
codex mcp add hbmodelstore --url https://api.delirium.com.cn/mcp
codex mcp get hbmodelstore
```

配置方式参见 [Codex 官方 MCP 说明](https://developers.openai.com/codex/mcp/)。

其他 Harness 使用其原生“添加远程 MCP”入口，填同一地址和 Streamable HTTP，不照搬 Codex
配置路径。没有配置权限或不支持远程 MCP 时说明连接条件。
只要求查数不等于授权改客户端全局配置，不静默修改。

验收以工具发现和一次 `list_docs` 成功为准，不以下载 ZIP、配置文件存在或浏览器打开地址
为准。MCP 地址是协议入口，不是网页，普通 GET 不一定返回页面。必要时刷新客户端连接。

## 文档查询

MCP 提供方法文档、研究正文和 HTTP API 定义：

- `list_docs()` 列出文档标题、`path` 和原文链接。
- `search_docs(query=..., limit=8)` 搜索正文及按配置分块的实验，支持中文，最多20条结果。
  优先把返回的 `read_args` 原样用于 `get_doc`，不从搜索摘要推断完整实验结论。
  可选 `kind="api"` 只查接口说明，`document` / `experiment` 分别筛选方法文档或实验；省略时搜索全部。
- `get_api(operation_id=...)` 读取 HTTP 接口完整定义，使用搜索结果的 `api_read_args`。
  此工具返回接口说明，不执行数据查询。
- `get_doc(path=..., start_line=1, max_lines=200)` 读取 Markdown，最多400行；只接受目录中的
  `/docs/...` 路径，不传完整 URL。首段的 `sections` 列出标题和起始行，可直达某组实验；
  `next_line` 非空时用它继续读取，不把首段当作全文。
- `get_doc(path=..., section=...)` 只读一组实验。`section` 取搜索结果或正文首页的 `experiments[].id`；
  此时 `start_line`、`next_line` 相对该实验，不会续读到下一组配置。不同观察窗口、调仓周期、入选比例分别保留。
- 更新历史：`get_doc(path="/docs/changelog")`。引用文档时保留返回的来源链接。

例如“利率债基金 60 日调仓 5% 入选”对应 `section="portfolio-rate-60d-top5"`，
“利率债基金 60 日观察窗口 Rank IC”对应 `section="rank-ic-rate-60d"`，两者不是同一实验。
面板组件口径、适用场景和调用读对应 Reference；模型推导、样本处理与验证按 MODEL.md
指定的文档 MCP 读取。分析指引独立负责如何比较、形成判断与表达。

实验文档提供各配置的收益、回撤、成本和压力区间；净值仅有首末摘要，不是完整日度路径。
文档中的日期是实验截止日，最新基金数据用 Skill 脚本查询。

## 数据查询

模型数据统一通过 [Skill 取数入口](data-access.md) 调用 HTTP API。MCP 仅提供上面的四个文档工具，
不提供模型数据工具。已有模型专用查询、分析与绘图脚本继续使用；完整响应直接保存为 JSON。
外部版转债截面由同一入口合并 API 模型结果和本地 Excel 行情，见 [Wind Excel 取数](wind-excel.md)。

## 代码中直接调用 HTTP API

用户询问 API 或需要编写取数代码时，用 `search_docs(query="百元溢价率历史接口", kind="api")`
按业务名称与用途查找接口，将命中结果的 `api_read_args` 原样传给 `get_api`。
已知模型标识或路径时，也可搜索 `convertible-bond-premium/history` 或 `market-groups-history`。
同一任务已取得所需定义时直接复用。

`get_api` 返回服务地址、HTTP 方法、路径、API 版本和完整 `operation`。
`operation.parameters`、`requestBody`（如有）、`responses` 由同一份后端 OpenAPI 生成，
包括默认值、限额、枚举与展开的返回字段；`operation.security` 和 `security_schemes` 描述认证。
递归结构保留循环处的 `$ref`，相关定义在同一响应的 `components` 中，无需另查文档。
这份契约对应已部署的文档版本，取数操作沿用模型 Reference 和 Skill 脚本。

连接的服务尚未提供 `kind` 或 `get_api` 时，沿用 `search_docs(query=...)`，再把结果中的
`read_args` 传给 `get_doc`。完整参考为 `get_doc(path="/docs/api-reference")`；首页的 `sections`
提供接口和响应 Schema 的起始行，可按需读取 `$ref` 指向的字段定义。无文档工具时读取同源
[API Markdown](https://api.delirium.com.cn/llms.mdx/docs/api-reference/content.md)。

按参考中的 HTTP 路径、参数和限额调用公开服务，不把 MCP 地址作为 REST 地址，使用 HTTP 参数名。已有 Skill 取数脚本满足需求时直接复用，不必另写客户端。

## 故障

MCP 返回 `isError=true` 表示查询失败，不是基金无数据。

- `422`：检查参数格式、范围和枚举。
- `429`：按返回提示等待。
- `503` 或连接超时：重试一次，仍失败则说明当前查询未完成。
- 工具未连接：按上文“安装与检查”确认连接。

成功响应中的空数组才表示当前条件没有已发布结果。
