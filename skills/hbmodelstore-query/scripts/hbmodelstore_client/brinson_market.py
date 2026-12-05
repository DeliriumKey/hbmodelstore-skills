"""Brinson endpoint returns from local Wind Excel, never from model contributions."""

from collections import defaultdict
from datetime import date, timedelta

CALENDAR_CODE = "000906.SH"
FX_CODE = "HKDCNY.EX"


def wind_stock_returns(keys, wind):
    from .fund_inputs import full_code, number

    # Each original identity is retained for the join, while shared stocks/dates
    # are fetched once across funds and classification variants in this call.
    targets = defaultdict(set)
    for _fund, start, code, _field, end in keys:
        if code.endswith((".SH", ".SZ", ".BJ", ".HK")):
            targets[start].add(code)
            targets[end].add(code)
    observations = defaultdict(dict)
    trading_dates = {}

    def fetch(codes, start, end, *, adjusted):
        codes = sorted(codes)
        for offset in range(0, len(codes), 50):
            batch = codes[offset:offset + 50]
            response = wind.query({
                "family": "wsd", "codes": batch, "fields": ["close"],
                "start": start, "end": end,
                "options": {"PriceAdj": "B"} if adjusted else {},
            })
            seen = set()
            for row in response["rows"]:
                code = full_code(row["code"])
                day = date.fromisoformat(row["date"]).isoformat()
                if code not in batch or not start <= day <= end or (code, day) in seen:
                    raise ValueError("Unexpected or duplicate stock price identity")
                seen.add((code, day))
                value = number(row.get("close"))
                if value is not None and value > 0:
                    old = observations[code].get(day)
                    if old is not None and old != value:
                        raise ValueError("Wind price changed during the local join")
                    observations[code][day] = value

    def earlier(day, n=14):
        return (date.fromisoformat(day) - timedelta(days=n)).isoformat()

    def asof(code, day, floor):
        days = [d for d in observations[code] if floor <= d <= day]
        return observations[code][max(days)] if days else None

    # The model uses Shanghai trading-day endpoints even for Hong Kong holdings.
    # Read a short index window to resolve those dates; do not assume a weekday.
    for report in sorted(targets):
        fetch([CALENDAR_CODE], earlier(report), report, adjusted=False)
        days = [d for d in observations[CALENDAR_CODE] if earlier(report) <= d <= report]
        if not days:
            raise ValueError(f"Missing Shanghai trading-date anchor near {report}")
        day = trading_dates[report] = max(days)
        fetch(targets[report], earlier(day), day, adjusted=True)
        if any(code.endswith(".HK") for code in targets[report]):
            fetch([FX_CODE], earlier(day), day, adjusted=False)

    # Only an end-window with no quote may need an earlier last observation (e.g.
    # a suspended stock). Fetch that interval for those codes, not every holding.
    fallbacks = defaultdict(set)
    for _fund, start, code, _field, end in keys:
        if start not in trading_dates or end not in trading_dates or code not in targets[start]:
            continue
        left, right = trading_dates[start], trading_dates[end]
        for source in ([code, FX_CODE] if code.endswith(".HK") else [code]):
            if (asof(source, left, earlier(left)) is not None
                    and asof(source, right, earlier(right)) is None):
                fallbacks[earlier(left), right, source != FX_CODE].add(source)
    for (start, end, adjusted), codes in sorted(fallbacks.items()):
        fetch(codes, start, end, adjusted=adjusted)

    result = []
    for fund, start, code, field, end in sorted(keys):
        value = None
        if start in trading_dates and end in trading_dates and code in targets[start]:
            left, right = trading_dates[start], trading_dates[end]
            floor = earlier(left)
            first, last = asof(code, left, floor), asof(code, right, floor)
            if code.endswith(".HK"):
                first_fx, last_fx = asof(FX_CODE, left, floor), asof(FX_CODE, right, floor)
                first = first * first_fx if first is not None and first_fx is not None else None
                last = last * last_fx if last is not None and last_fx is not None else None
            if first is not None and last is not None:
                value = last / first - 1
        result.append({"fund_code": fund, "report_date": start, "period_end": end,
                       "security_code": code, "field": field,
                       "value": str(value) if value is not None else None})
    return result
