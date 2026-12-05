"""New-issue field mappings and exact event joins; Excel execution is shared."""

import re
from datetime import date
from decimal import Decimal, InvalidOperation

from .excel_records import read_records

COMMON = ("issue_price", "first_day_open", "first_day_close", "first_day_average")
EXTRA = {
    "hs": ("offline_rate_a", "offline_rate_b", "offline_cap"),
    "bse": ("online_rate", "online_cap"),
    "reits": ("offline_rate", "offline_cap"),
}
HEADERS = [
    "market",
    "code",
    "subscription_date",
    "listing_date",
    *COMMON,
    "offline_rate_a",
    "offline_rate_b",
    "offline_rate",
    "online_rate",
    "offline_cap",
    "online_cap",
]


def event_key(row):
    code = row["code"]
    if not isinstance(code, str) or not re.fullmatch(r"\d{6}\.(SH|SZ|BJ)", code):
        raise ValueError("Use a complete uppercase security code")
    days = []
    for key in ("subscription_date", "listing_date"):
        value = row.get(key)
        if isinstance(value, (float, int)) and not isinstance(value, bool):
            from .wind_excel import excel_day

            value = excel_day(value)
        days.append(date.fromisoformat(str(value)[:10]).isoformat() if value else None)
    return code, *days


def numeric(value, *, scale="1", rate=False):
    if value in (None, ""):
        return None
    if isinstance(value, bool):
        raise ValueError("Boolean is not an issuance value")
    try:
        number = Decimal(str(value)) * Decimal(scale)
    except InvalidOperation as error:
        raise ValueError("Invalid issuance value") from error
    if not number.is_finite() or number < 0 or rate and number > 1:
        raise ValueError("Issuance value outside the allowed range")
    return format(number, "f") if number or rate else None


def read_issues(path, market):
    fields = COMMON + EXTRA[market]
    rows = read_records(
        path, "发行数据", ["market", "code", "subscription_date", "listing_date", *fields]
    )
    return [row for row in rows if row["market"] == market]


def wind_issues(rows, market, wind):
    """Use published event identities; retrieve Wind WSS facts in bounded batches."""
    outputs = []
    reit = market == "reits"
    price_field = "issue_price" if reit else "ipo_price"
    dates = (
        ["fund__reitsoffstdate", "fund__reitslisteddate"] if reit else ["ipo_issuedate", "ipo_date"]
    )
    fields = [price_field, "ipo_open", "ipo_close", "ipo_avgprice", *dates]
    fields += {
        "hs": ["ipo_op_uplimit"],
        "bse": ["ipo_cashratio", "ipo_sshares_uplimit"],
        "reits": ["fund_reitsoiratio", "fund_maxfduntoffex", "fund_reitsoishare"],
    }[market]
    for start in range(0, len(rows), 50):
        batch = rows[start : start + 50]
        codes = [row["code"] for row in batch]

        def query(request_fields, options=None, *, codes=codes):
            result = wind.query(
                {
                    "family": "wss",
                    "codes": codes,
                    "fields": request_fields,
                    "options": options or {},
                }
            )
            records = result["rows"]
            if len(records) != len(codes) or {r["code"] for r in records} != set(codes):
                raise ValueError("Wind issuance codes differ from the request")
            return {r["code"]: r for r in records}

        values = query(fields)
        rates = (
            {
                kind: query(["ipo_lotteryrate_abc"], {"instituteType": index})
                for kind, index in (("a", 1), ("b", 2))
            }
            if market == "hs"
            else {}
        )
        for published in batch:
            row = values[published["code"]]
            out = {
                "market": market,
                "code": row["code"],
                "subscription_date": row[dates[0]],
                "listing_date": row[dates[1]],
            }
            if event_key(out) != event_key(published):
                raise ValueError(f"Wind event dates differ for {published['code']}")
            out["subscription_date"], out["listing_date"] = event_key(out)[1:]
            out["issue_price"] = numeric(row[price_field])
            for basis, field in (
                ("open", "ipo_open"),
                ("close", "ipo_close"),
                ("average", "ipo_avgprice"),
            ):
                out[f"first_day_{basis}"] = (
                    numeric(row[field]) if published["listing_date"] else None
                )
            if market == "hs":
                out.update(
                    {
                        f"offline_rate_{kind}": numeric(
                            rates[kind][row["code"]]["ipo_lotteryrate_abc"], scale="0.01", rate=True
                        )
                        for kind in ("a", "b")
                    }
                )
                out["offline_cap"] = numeric(row["ipo_op_uplimit"], scale="10000")
                if published.get("has_offline") is False:
                    out.update({key: None for key in EXTRA[market]})
            elif market == "bse":
                out.update(
                    online_rate=numeric(row["ipo_cashratio"], scale="0.01", rate=True),
                    online_cap=numeric(row["ipo_sshares_uplimit"]),
                )
            else:
                out.update(
                    offline_rate=numeric(row["fund_reitsoiratio"], scale="0.01", rate=True),
                    offline_cap=numeric(row["fund_maxfduntoffex"])
                    or numeric(row["fund_reitsoishare"]),
                )
            outputs.append(out)
    return outputs


def merge_issues(payload, inputs, market):
    fields = COMMON + EXTRA[market]
    lookup, dates_by_code = {}, {}
    for row in inputs:
        key = event_key(row)
        if key in lookup:
            raise ValueError("Duplicate issuance code and dates in Excel")
        lookup[key] = row
        dates_by_code.setdefault(key[0], set()).add(key[1:])
    rows, matched, missing = [], 0, 0
    for published in payload["rows"]:
        key = event_key(published)
        local = lookup.get(key)
        if local is None and key[0] in dates_by_code:
            raise ValueError(f"Excel event dates differ for {key[0]}")
        values = {
            field: numeric(local.get(field), rate="rate" in field) if local else None
            for field in fields
        }
        missing += sum(value is None for value in values.values())
        matched += local is not None
        rows.append({**published, **values})
    return {
        **payload,
        "rows": rows,
        "local_data": {
            "source": "local_excel",
            "matched_rows": matched,
            "unmatched_rows": len(rows) - matched,
            "missing_values": missing,
            "keys": ["code", "subscription_date", "listing_date"],
        },
    }


def complete_issues(payload, market, *, workbook=None, model_only=False, wind=None, offline=False):
    rows = payload.get("rows", [])
    if not rows or all(all(key in row for key in COMMON + EXTRA[market]) for row in rows):
        return payload
    keys = [event_key(row) for row in rows]
    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate issuance identities in API response")
    if model_only:
        if workbook:
            raise ValueError("Choose model-only or Excel inputs")
        return payload
    if workbook:
        inputs = read_issues(workbook, market)
    elif offline:
        raise ValueError("--input needs saved Excel inputs or --model-only; Wind is not called")
    elif wind is not None:
        inputs = wind_issues(rows, market, wind)
    else:
        import os

        if os.name != "nt":
            raise ValueError(
                "External issuance data needs --market-workbook with saved 发行数据; "
                "Windows can use Wind Excel directly. "
                "Use --model-only for published calculations."
            )
        from .wind_excel import WindExcel

        with WindExcel() as session:
            inputs = wind_issues(rows, market, session)
    return merge_issues(payload, inputs, market)
