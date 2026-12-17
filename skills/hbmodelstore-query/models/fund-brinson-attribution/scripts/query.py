#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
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


def request(endpoint: str, params: dict[str, object], **inputs) -> int:
    try:
        payload = query_data("/models/fund-brinson-attribution/" + endpoint, params, **inputs)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        print(json.dumps({"ok": False, "status": exc.code, "detail": detail}), file=sys.stderr)
        return 1
    except (urllib.error.URLError, TimeoutError) as exc:
        error = exc.reason if hasattr(exc, "reason") else exc
        print(json.dumps({"ok": False, "error": str(error)}), file=sys.stderr)
        return 1
    print(json.dumps({"ok": True, "data": payload}, ensure_ascii=False, default=str))
    return 0


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description="Query public fund Brinson attribution")
    commands = result.add_subparsers(dest="command", required=True)
    history = commands.add_parser("history")
    history.add_argument("--fund-code", required=True)
    history.add_argument("--limit", type=int, choices=range(1, 41), default=40)
    for target in [history]:
        target.add_argument("--industry-level", type=int, choices=[1, 2, 3], default=1)
        target.add_argument("--merge-to-2021", action=argparse.BooleanOptionalAction, default=None)
        target.add_argument("--merge-hk", action="store_true")
    search = commands.add_parser("search")
    search.add_argument("--query", required=True)
    search.add_argument("--limit", type=int, choices=range(1, 21), default=10)
    for name in ("period", "industry-holdings"):
        command = commands.add_parser(name)
        command.add_argument("--fund-code", required=True)
        command.add_argument("--period-end", required=True, type=date.fromisoformat)
        command.add_argument("--input-workbook", type=Path)
        command.add_argument("--model-only", action="store_true")
        command.add_argument("--industry-level", type=int, choices=[1, 2, 3], default=1)
        command.add_argument("--merge-to-2021", action=argparse.BooleanOptionalAction, default=None)
        command.add_argument("--merge-hk", action="store_true")
    mapping = commands.add_parser("industry-mapping")
    mapping.add_argument("--table", choices=["history", "market"], default="market")
    mapping.add_argument("--industry-level", type=int, choices=[1, 2, 3])
    mapping.add_argument("--stock-code")
    mapping.add_argument("--report-date", type=date.fromisoformat)
    mapping.add_argument("--limit", type=int, choices=range(1, 1001), default=1000)
    mapping.add_argument("--offset", type=int, default=0)
    return result


def main() -> int:
    args = parser().parse_args()
    if args.command == "search":
        return request("search", {"q": args.query, "limit": args.limit})
    if args.command == "industry-mapping":
        return request(
            args.command,
            {
                key: value
                for key, value in vars(args).items()
                if key != "command" and value is not None
            },
        )
    if not FUND_CODE.fullmatch(args.fund_code.strip()):
        parser().error("--fund-code must be six digits with optional .OF suffix")
    parameters: dict[str, object] = {"fund_code": args.fund_code.strip()}
    parameters.update(
        industry_level=args.industry_level,
        merge_to_2021=str(args.merge_to_2021 is not False).lower(),
        merge_hk=str(args.merge_hk).lower(),
    )
    if args.command == "history":
        parameters["limit"] = args.limit
        return request("history", parameters)
    parameters["period_end"] = args.period_end.isoformat()
    if args.command == "industry-holdings":
        parameters.update(
            industry_level=args.industry_level,
            merge_to_2021=str(args.merge_to_2021 is not False).lower(),
            merge_hk=str(args.merge_hk).lower(),
        )
        return request(
            args.command,
            parameters,
            market_workbook=args.input_workbook,
            model_only=args.model_only,
        )
    inputs = (
        dict(market_workbook=args.input_workbook, model_only=args.model_only)
        if args.command == "period"
        else {}
    )
    return request("period", parameters, **inputs)


if __name__ == "__main__":
    raise SystemExit(main())
