"""Join fund disclosures by exact identity/report date; reuse the common Excel engine."""

import os
import re
from collections import defaultdict
from copy import deepcopy
from datetime import date
from decimal import Decimal, InvalidOperation

from .excel_records import read_records

DURATION = "/models/bond-fund-timeseries-factor/disclosed-duration/history"
EQUITY = "/models/equity-fund-timeseries-factor"
BRINSON = "/models/fund-brinson-attribution"
PATHS = {
    DURATION,
    *(EQUITY + "/" + p for p in ("history", "cross-section")),
    *(BRINSON + "/" + p for p in ("period", "periods", "industry-holdings")),
}
HEADERS = ("fund_code", "report_date", "security_code", "field", "value")
# Existing disclosure workbooks remain valid. Stock returns additionally identify
# their interval end; a start date alone is not a return identity.
RETURN_HEADERS = (*HEADERS, "period_end")
SHEET = "基金披露"
WSS = {"disclosed_duration": "risk_durationupdate", "cb_weight_percent": "prt_convertiblebondtonav"}
WSET = {
    "portfolio_nav_weight": ("allfundhelddetail", "stock_code", "proportiontonetvalue"),
    "input_nav_weight": ("bondhelddetails", "bondcode", "fundnet"),
}


def full_code(value, *, fund=False):
    value = str(value).strip().upper()
    pattern = r"\d{6}(?:!\d+)?\.OF" if fund else r"[A-Z0-9!_-]+\.[A-Z0-9]+"
    if not re.fullmatch(pattern, value):
        raise ValueError(f"A complete {'fund' if fund else 'security'} code is required: {value}")
    # Match the production holding identity convention, without inferring an exchange.
    if not fund and value.endswith(".HK"):
        number = value[:-3].lstrip("0") or "0"
        if not number.isdigit() or len(number) > 4:
            raise ValueError("Invalid Hong Kong security identity")
        value = number.zfill(4) + ".HK"
    return value


def number(value):
    if value in (None, ""):
        return None
    try:
        result = Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError("Disclosure value must be numeric or empty") from error
    if not result.is_finite():
        raise ValueError("Disclosure value must be finite")
    return result


def record_key(row):
    field = row["field"]
    if field not in WSS and field not in WSET and field != "security_return":
        raise ValueError(f"Unknown disclosure field: {field}")
    fund = full_code(row["fund_code"], fund=True)
    day = date.fromisoformat(str(row["report_date"])).isoformat()
    security = (
        full_code(row["security_code"]) if field in WSET or field == "security_return" else ""
    )
    if field in WSS and row.get("security_code") not in (None, ""):
        raise ValueError("Fund-level disclosure must not have a security code")
    end = ""
    if field == "security_return":
        end = date.fromisoformat(str(row.get("period_end"))).isoformat()
        if end <= day:
            raise ValueError("Stock return needs a period end after its report date")
    return fund, day, security, field, end


def slots(path, payload):
    """Return mutable business cells and their local-data identity, not model outputs."""
    result = []

    def add(row, field, fund, day, security="", end=""):
        if field not in row:
            key = record_key({**dict(zip(HEADERS, (fund, day, security, field, None), strict=True)),
                              "period_end": end})
            result.append((row, field, key))

    if path == DURATION:
        for row in payload["points"]:
            add(row, "disclosed_duration", payload["fund_code"], row["report_date"])
    elif path.startswith(EQUITY + "/"):
        for row in payload["rows"]:
            add(row, "cb_weight_percent", row["code"], row["report_date"])
    else:
        details = payload["periods"] if path.endswith("/periods") else [payload]
        for detail in details:
            for collection, field in (
                ("securities", "portfolio_nav_weight"),
                ("convertible_bonds", "input_nav_weight"),
            ):
                for row in detail.get(collection, []):
                    add(
                        row,
                        field,
                        detail.get("input_fund_code"),
                        detail["period"]["period_start"],
                        row["security_code"],
                    )
                    if collection == "securities":
                        add(row, "security_return", detail.get("input_fund_code"),
                            detail["period"]["period_start"], row["security_code"],
                            detail["period"]["period_end"])
    return result


def wind_records(keys, wind):
    """Only field/date mappings live here. Excel execution stays generic."""
    groups = defaultdict(set)
    for fund, day, _security, field, _end in keys:
        if field != "security_return":
            groups[(day, field)].add(fund)
    records = []
    for (day, field), funds in sorted(groups.items()):
        if field in WSS:
            codes = sorted(funds)
            for offset in range(0, len(codes), 50):
                batch = codes[offset : offset + 50]
                response = wind.query(
                    {
                        "family": "wss",
                        "codes": batch,
                        "fields": [WSS[field]],
                        "options": {"rptDate": day.replace("-", "")},
                    }
                )
                seen = set()
                for row in response["rows"]:
                    fund = full_code(row["code"], fund=True)
                    if fund not in batch or fund in seen:
                        raise ValueError("Wind returned a different or duplicate fund")
                    seen.add(fund)
                    value = number(row[WSS[field]])
                    records.append(
                        dict(
                            zip(
                                HEADERS,
                                (fund, day, "", field, str(value) if value is not None else None),
                                strict=True,
                            )
                        )
                    )
        else:
            dataset, code_field, weight_field = WSET[field]
            for fund in sorted(funds):
                response = wind.query(
                    {
                        "family": "wset",
                        "dataset": dataset,
                        "fields": [code_field, weight_field],
                        "options": {"windcode": fund, "rptdate": day.replace("-", "")},
                    }
                )
                totals = {}
                for row in response["rows"]:
                    raw_code = row.get(code_field)
                    if not raw_code or str(raw_code).lower() == "total":
                        continue
                    security = full_code(raw_code)
                    key = fund, day, security, field, ""
                    if key not in keys:
                        continue
                    weight = number(row[weight_field])
                    # Production combines multiple disclosed lots of the same holding.
                    if weight is not None and weight > 0:
                        totals[security] = totals.get(security, Decimal(0)) + weight / 100
                for security, value in totals.items():
                    records.append(
                        dict(zip(HEADERS, (fund, day, security, field, str(value)), strict=True))
                    )
    return_keys = {key for key in keys if key[3] == "security_return"}
    if return_keys:
        from .brinson_market import wind_stock_returns

        records.extend(wind_stock_returns(return_keys, wind))
    return records


def complete_fund_inputs(
    path, payload, *, workbook=None, model_only=False, wind=None, offline=False
):
    if path not in PATHS:
        return payload
    result = deepcopy(payload)
    cells = slots(path, result)
    if not cells:
        return payload  # Internal contract, including its genuine nulls, stays unchanged.
    workbook = workbook or os.environ.get("HBMODELSTORE_INPUT_WORKBOOK")
    if model_only:
        if workbook:
            raise ValueError("Choose model-only or local Excel inputs")
        return payload  # Absence marks a local-only field; null remains genuine missing data.
    keys = {key for _, _, key in cells}
    if workbook:
        records = read_records(workbook, SHEET, HEADERS)
    elif offline:
        raise ValueError("--input needs saved Excel inputs or --model-only; Wind is not called")
    elif wind is not None:
        records = wind_records(keys, wind)
    elif os.name == "nt":
        from .wind_excel import WindExcel

        with WindExcel() as session:
            records = wind_records(keys, session)
    else:
        raise ValueError(
            "Fund disclosures need --input-workbook (sheet 基金披露) or "
            "HBMODELSTORE_INPUT_WORKBOOK; on Windows the Skill can query Wind Excel directly. "
            "Use --model-only for published model outputs."
        )
    lookup = {}
    for record in records:
        key = record_key(record)
        if key in lookup:
            raise ValueError(f"Duplicate disclosure identity: {key}")
        lookup[key] = number(record.get("value"))
    if workbook and not keys.intersection(lookup):
        raise ValueError("Excel has no matching fund, report date, security and field")
    matched, missing = set(), set()
    for row, field, key in cells:
        value = lookup.get(key)
        if field == "cb_weight_percent":
            # The model uses confirmed-empty as zero, not an unknown/missing response.
            if row.get("cb_confirmed_empty") and key in lookup and value is None:
                value = Decimal(0)
            if value is not None and value < Decimal("-1e-8"):
                raise ValueError("Invalid disclosed convertible allocation")
            if value is not None:
                value = max(value, Decimal(0))
        elif field == "security_return":
            if value is not None and value < -1:
                raise ValueError("Stock return cannot be below -100%")
        elif value is not None and value < 0:
            raise ValueError("Negative disclosure duration or holding weight")
        # Model API types differ: equity values are JSON numbers, other decimals are strings.
        row[field] = (
            (float(value) if field == "cb_weight_percent" else str(value))
            if value is not None
            else None
        )
        (matched if value is not None else missing).add(key)
    result["local_data"] = {
        "source": "local_excel",
        "matched_cells": len(matched),
        "missing_cells": len(missing),
    }
    return result
