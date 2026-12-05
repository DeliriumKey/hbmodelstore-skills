"""Read model HTTP APIs and assemble external inputs locally.

One entry for both audiences. No MCP data calls and no database connection.
"""

import argparse
import json
import os
import re
from pathlib import Path
from urllib.parse import urlencode

from .public_data import DEFAULT_API_ORIGIN, api_url, fetch_json, load_json
from .read_market import read_market

QMC = "/models/convertible-bond-qmc"
MARKET_FIELDS = ("market_price", "conversion_value", "pure_bond_value")
WIND_FIELDS = dict(zip(MARKET_FIELDS, ("dirtyprice", "convvalue", "strbvalue"), strict=True))


def get(path, params=None, *, api_origin=DEFAULT_API_ORIGIN):
    if not re.fullmatch(r"/models(?:/[a-z0-9-]+)*", path):
        raise ValueError("Use a /models HTTP API path")
    params = {k: v for k, v in (params or {}).items() if v is not None}
    query = urlencode(params, doseq=True)
    payload = fetch_json(
        api_url(path, api_origin=api_origin) + ("?" + query if query else ""), timeout=60
    )
    if not isinstance(payload, dict):
        raise ValueError("Expected a model API object")
    return payload


def pages(path, params, *, api_origin=DEFAULT_API_ORIGIN):
    """Complete offset pagination without changing filters or the model date."""
    params = dict(params)
    if int(params.get("offset", 0)) != 0:
        raise ValueError("--all starts at offset 0")
    first = get(path, params, api_origin=api_origin)
    if path in {"/models/new-issue-return/" + market for market in ("hs", "bse", "reits")}:
        rows, following, offset = list(first["rows"]), first["next_offset"], 0
        while following is not None:
            if (
                not isinstance(following, int)
                or following <= offset
                or following > 10000
                or not rows
            ):
                raise ValueError("Invalid issuance pagination; narrow the interval")
            offset = following
            page = get(path, {**params, "offset": offset}, api_origin=api_origin)
            rows.extend(page["rows"])
            following = page["next_offset"]
            if not page["rows"] and following is not None:
                raise ValueError("Empty issuance page before completion")
        if len(rows) > 10500 or len({row["issue_id"] for row in rows}) != len(rows):
            raise ValueError("Duplicate or oversized issuance result")
        return {**first, "rows": rows, "next_offset": None}
    if not isinstance(first.get("rows"), list) or not isinstance(first.get("total"), int):
        raise ValueError("--all requires an offset-paginated rows/total API")
    rows = list(first["rows"])
    day = first.get("model_date")
    if day:
        params["date"] = day
    while len(rows) < first["total"]:
        if not rows:
            raise ValueError("Empty page before the declared total")
        page = get(path, {**params, "offset": len(rows)}, api_origin=api_origin)
        if (
            page.get("total") != first["total"]
            or page.get("model_date") != day
            or page.get("offset") != len(rows)
            or not page.get("rows")
        ):
            raise ValueError(
                "Model pagination changed during the query; no partial result returned"
            )
        rows.extend(page["rows"])
    if len(rows) != first["total"]:
        raise ValueError("Pagination row count exceeds total")
    return {**first, "rows": rows, "offset": 0, "next_offset": None, "has_more": False}


def wind_market(codes, day, *, wind=None):
    """Model-specific field mapping; all Excel mechanics remain in wind_excel.py."""
    from .wind_excel import WindExcel

    request = {
        "family": "wss",
        "codes": codes,
        "fields": list(WIND_FIELDS.values()),
        "options": {"tradeDate": day.replace("-", "")},
    }
    if wind is None:
        with WindExcel() as session:
            result = session.query(request)
    else:
        result = wind.query(request)
    return {
        "model_date": day,
        "rows": [
            {
                "bond_code": row["code"],
                "market_date": day,
                **{key: row[field] for key, field in WIND_FIELDS.items()},
            }
            for row in result["rows"]
        ],
        "request": result["request"],
        "formula": result["formula"],
    }


def merge_market(payload, market, *, complete_cross_section=False):
    """Same result columns as the internal API; keep model outputs unchanged."""
    if payload.get("model_date") != market.get("model_date"):
        raise ValueError("Excel and model dates differ")
    day = payload["model_date"]
    lookup = {}
    for row in market["rows"]:
        key = (row["bond_code"], row["market_date"])
        if key[1] != day or key in lookup:
            raise ValueError("Duplicate code or mismatched date in Excel")
        lookup[key] = row
    rows, matched = [], 0
    for row in payload["rows"]:
        local = lookup.get((row["bond_code"], row["model_date"]))
        if local and all(local.get(key) is not None for key in MARKET_FIELDS):
            matched += 1
        rows.append({**row, **{key: local.get(key) if local else None for key in MARKET_FIELDS}})
    return {
        **payload,
        "rows": rows,
        "market_data": {
            "source": "local_excel",
            "model_date": day,
            "matched_rows": matched,
            "missing_rows": len(rows) - matched,
            "grouping_available": complete_cross_section and matched == len(rows),
        },
    }


def complete_market_history(payload, *, workbook=None, model_only=False, wind=None, offline=False):
    rows = payload.get("rows", [])
    if not rows or all(all(field in row for field in MARKET_FIELDS) for row in rows):
        return payload
    code = payload["bond_code"]
    dates = [row["model_date"] for row in rows]
    if len(set(dates)) != len(dates) or any(row["bond_code"] != code for row in rows):
        raise ValueError("History contains duplicate dates or mixed bond codes")
    if model_only:
        if workbook:
            raise ValueError("Choose model-only or Excel inputs")
        return payload
    if workbook:
        market = read_market(workbook)["rows"]
    else:
        if offline:
            raise ValueError("--input needs saved Excel inputs or --model-only; Wind is not called")
        if wind is None:
            if os.name != "nt":
                raise ValueError(
                    "History needs --market-workbook or Wind Excel; "
                    "use --model-only for model results"
                )
            from .wind_excel import WindExcel

            with WindExcel() as session:
                return complete_market_history(payload, wind=session)
        response = wind.query({
            "family": "wsd", "codes": [code], "fields": list(WIND_FIELDS.values()),
            "start": min(dates), "end": max(dates),
            "options": {"Days": "Trading", "TradingCalendar": "SSE", "Fill": "Blank"},
        })
        market = [{"bond_code": row["code"], "market_date": row["date"],
                   **{field: row[source] for field, source in WIND_FIELDS.items()}}
                  for row in response["rows"]]
    lookup = {}
    for row in market:
        key = row["bond_code"], row["market_date"]
        if key in lookup:
            raise ValueError("Duplicate history code and date in Excel")
        lookup[key] = row
    keys = {(code, day) for day in dates}
    if workbook and not keys.intersection(lookup):
        raise ValueError("Excel has no matching history code and date")
    merged, matched = [], 0
    for row in rows:
        local = lookup.get((code, row["model_date"]), {})
        merged.append({**row, **{field: local.get(field) for field in MARKET_FIELDS
                                if field not in row}})
        matched += all(merged[-1].get(field) is not None for field in MARKET_FIELDS)
    return {**payload, "rows": merged, "market_data": {"source": "local_excel",
            "matched_rows": matched, "missing_rows": len(rows) - matched}}


def query_data(
    path, params=None, *, all_pages=False, market_workbook=None, model_only=False, wind=None,
    input_path=None, api_origin=DEFAULT_API_ORIGIN, audience=None,
):
    """Query HTTP and complete local inputs, or read saved JSON without HTTP/Wind.

    api_origin is per call; model_only is a local switch, never an HTTP parameter.
    audience='internal' always returns the API payload without an Excel fallback.
    With audience omitted, complete API fields are used unchanged; omitted input
    fields are completed by the existing Excel adapters.
    """
    if audience not in (None, "internal", "external"):
        raise ValueError("Unknown service audience")
    params = dict(params or {})
    offline = input_path is not None
    if offline:
        if params or all_pages or wind is not None:
            raise ValueError("--input uses saved rows only; omit --param, --all and Wind clients")
        if not re.fullmatch(r"/models(?:/[a-z0-9-]+)*", path):
            raise ValueError("Use a /models HTTP API path")
        payload = load_json(input_path)
    else:
        payload = (
            pages(path, params, api_origin=api_origin) if all_pages
            else get(path, params, api_origin=api_origin)
        )
    if audience == "internal":
        return payload  # Full API contract; never open Excel as an internal fallback.
    from .fund_inputs import PATHS, complete_fund_inputs

    if path in PATHS:
        return complete_fund_inputs(path, payload, workbook=market_workbook,
                                    model_only=model_only, wind=wind, offline=offline)
    if path in {"/models/new-issue-return/" + market for market in ("hs", "bse", "reits")}:
        from .issue_inputs import complete_issues

        return complete_issues(
            payload,
            path.rsplit("/", 1)[1],
            workbook=market_workbook,
            model_only=model_only,
            wind=wind,
            offline=offline,
        )
    if path == QMC + "/history":
        return complete_market_history(payload, workbook=market_workbook,
                                       model_only=model_only, wind=wind, offline=offline)
    if path != QMC + "/cross-section":
        if market_workbook:
            raise ValueError("Local Excel inputs are not used by this model endpoint")
        return payload
    rows = payload.get("rows", [])
    if not rows:
        return payload
    if len({r["bond_code"] for r in rows}) != len(rows) or any(
        row["model_date"] != payload["model_date"] for row in rows
    ):
        raise ValueError("Cross-section contains duplicate bonds or mixed dates")
    # Contract detection avoids an extra service-discovery request for every query.
    external = any(any(key not in row for key in MARKET_FIELDS) for row in rows)
    if not external:
        return payload
    complete = (
        not offline and payload.get("total") == len(rows)
        and not params.get("q") and not params.get("bond_type")
    )
    if model_only:
        if market_workbook:
            raise ValueError("Choose model-only or Excel inputs")
        market = {"model_date": payload["model_date"], "rows": []}
    elif market_workbook:
        market = read_market(market_workbook, payload["model_date"])
    elif offline:
        raise ValueError("--input needs saved Excel inputs or --model-only; Wind is not called")
    elif wind is not None or os.name == "nt":
        market = wind_market([row["bond_code"] for row in rows], payload["model_date"], wind=wind)
    else:
        raise ValueError(
            "External QMC needs --market-workbook with saved same-date Excel values; "
            "on Windows it can query Wind Excel directly. Use --model-only for model results alone."
        )
    return merge_market(payload, market, complete_cross_section=complete)


def parse_params(values):
    params = {}
    for item in values:
        key, separator, value = item.partition("=")
        if not separator or not re.fullmatch(r"[a-z][a-z0-9_]*", key):
            raise ValueError("Use --param key=value with HTTP parameter names")
        if key in params:
            params[key] = (
                [*params[key], value] if isinstance(params[key], list) else [params[key], value]
            )
        else:
            params[key] = value
    return params


def main(*, default_api_origin=DEFAULT_API_ORIGIN, default_audience=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "path",
        help="HTTP /models path from the capability reference",
    )
    parser.add_argument(
        "--param",
        action="append",
        default=[],
        help="Repeat key=value; repeat the same key for array parameters",
    )
    parser.add_argument(
        "--all", dest="all_pages", action="store_true", help="Read every offset page"
    )
    parser.add_argument(
        "--input", dest="input_path", type=Path,
        help="Read saved API JSON instead of querying; no HTTP or Wind calls",
    )
    parser.add_argument("--market-workbook", "--input-workbook", type=Path)
    parser.add_argument("--model-only", action="store_true")
    parser.add_argument("--api-origin", default=default_api_origin)
    parser.add_argument("--audience", choices=("internal", "external"), default=default_audience)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.output:
        sources = (args.input_path, args.market_workbook,
                   os.environ.get("HBMODELSTORE_INPUT_WORKBOOK"))
        if any(source and args.output.resolve() == Path(source).resolve() for source in sources):
            parser.error("--output must not overwrite the input JSON or Excel workbook")
    result = query_data(
        args.path,
        parse_params(args.param),
        all_pages=args.all_pages,
        market_workbook=args.market_workbook,
        model_only=args.model_only,
        input_path=args.input_path,
        api_origin=args.api_origin,
        audience=args.audience,
    )
    text = json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
        print(args.output)
    else:
        print(text)


if __name__ == "__main__":
    main()
