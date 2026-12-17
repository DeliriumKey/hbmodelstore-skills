"""Public read-only Brinson transport; no database or model dependencies."""

from __future__ import annotations

import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
from public_data import api_url
from query import query_data

BASE_URL = api_url("/models/fund-brinson-attribution")
FUND_CODE = re.compile(r"^[0-9]{6}(?:!\d+)?(?:\.OF)?$", re.IGNORECASE)


def normalize_code(value: str) -> str:
    if not FUND_CODE.fullmatch(value.strip()):
        raise ValueError("fund code must be six digits with optional !n and .OF suffixes")
    return value.strip().upper().removesuffix(".OF") + ".OF"


def fetch(
    endpoint: str,
    fund_code: str,
    *,
    period_end: str | None = None,
    period_ends: list[str] | tuple[str, ...] | None = None,
    limit=40,
    industry_level=1,
    merge_to_2021=True,
    merge_hk=False,
    market_workbook=None,
    model_only=False,
):
    code = normalize_code(fund_code)
    if industry_level not in (1, 2, 3) or isinstance(industry_level, bool):
        raise ValueError("industry_level must be 1, 2 or 3")
    if not isinstance(merge_to_2021, bool) or not isinstance(merge_hk, bool):
        raise ValueError("industry merge options must be booleans")
    # Match the single-period request even when the server reads an older publication.
    params = {
        "fund_code": code,
        "industry_level": industry_level,
        "merge_to_2021": str(merge_to_2021).lower(),
        "merge_hk": str(merge_hk).lower(),
    }
    if endpoint == "history":
        if not 1 <= limit <= 40:
            raise ValueError("history limit must be between 1 and 40")
        params["limit"] = limit
    elif endpoint == "period":
        params["period_end"] = date.fromisoformat(period_end).isoformat()
    elif endpoint == "periods":
        if not isinstance(period_ends, (list, tuple)) or not 1 <= len(period_ends) <= 40:
            raise ValueError("batch period_ends must contain between 1 and 40 dates")
        dates = []
        for value in period_ends:
            if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
                raise ValueError("batch period_ends must use YYYY-MM-DD")
            if value[5:] not in {"06-30", "12-31"}:
                raise ValueError("batch period_ends must be June 30 or December 31")
            dates.append(value)
        if len(set(dates)) != len(dates):
            raise ValueError("batch period_ends must be unique")
        params["period_ends"] = dates
    else:
        raise ValueError("unsupported public endpoint")
    try:
        inputs = (
            dict(market_workbook=market_workbook, model_only=model_only)
            if endpoint in {"period", "periods"}
            else {}
        )
        return query_data("/models/fund-brinson-attribution/" + endpoint, params, **inputs)
    except urllib.error.HTTPError as exc:
        raise ValueError(f"public API {endpoint}: HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise ValueError(f"public API {endpoint}: network failure ({exc})") from exc
