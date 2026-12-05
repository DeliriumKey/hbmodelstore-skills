# Wind Excel 取数

`scripts/wind_excel.py` 统一执行 WSS、WSD、WSET。调用方只提供代码、字段、日期或数据集及
选项；Excel 启动、公式、异步等待、结果读取和进程退出由同一个适配器完成。
取数在用户已登录 Wind 的 Windows 桌面执行，需要 Excel、Wind 插件与 `pywin32`。
它不调用 WindPy，不上传本地行情，也不连接数据库。

## 请求与结果

把请求保存为 JSON，再执行：

```bash
python scripts/wind_excel.py --request request.json --output result.json --xlsx result.xlsx
```

三个请求示例：

```json
{"family":"wss","codes":["600000.SH","000001.SZ"],"fields":["close","volume"],"options":{"tradeDate":"20261112","cycle":"D","priceAdj":"U"}}
```

```json
{"family":"wsd","codes":["600000.SH"],"fields":["close"],"start":"2026-11-11","end":"2026-11-12","options":{"Days":"Trading","TradingCalendar":"SSE","Fill":"Blank","PriceAdj":"U"}}
```

```json
{"family":"wset","dataset":"sectorconstituent","fields":["wind_code","sec_name"],"options":{"date":"2026-11-12","windcode":"000300.SH"}}
```

WSS 返回 `code` 和字段列；WSD 返回 `date`、`code` 和字段列；WSET 按请求的 `fields`
返回记录。JSON 同时保留请求、Wind 返回公式和 `no_data`；XLSX 第一行就是表头，第二行起
为保存值，不增加标题、说明或留白行。零、负值和源端缺失保持原含义。

WSD 支持一只证券多字段，或多只证券同一字段。字段和选项使用 Wind Excel 的定义；
例如后复权价使用 `PriceAdj=B`，WSS 同时用 `cycle=D`，不要改成未经验证的数字枚举。
WSET 数据集由 `dataset` 指定，不限定为某种基金或债券表。

Python 中可复用一个会话：

```python
from wind_excel import WindExcel

with WindExcel() as wind:
    result = wind.query(request)
```

每次请求使用新工作簿，避免长表残留或旧公式缓存。等待期间只读结果，不重复提交公式；
限额、登录、权限错误或超时会停止当前调用。只关闭本脚本创建的 Excel，不处理用户其他工作簿。

已保存的转债 Excel 可在任何系统用 `scripts/query.py --market-workbook` 合并，无需再启动 Excel。
