#!/usr/bin/env python3
"""Export complete bounded issuance tables through the public read-only API."""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
from query import query_data

BASE = "/models/new-issue-return"
STARTS = {"hs": "2023-04-10", "bse": "2021-11-15", "reits": "2021-06-21"}


def fetch(endpoint, params, **kwargs):
    return query_data(BASE + "/" + endpoint, params, **kwargs)


def export_tables(start=None, end=None, *, market_workbook=None, model_only=False, wind=None):
    info = fetch("info", {})
    tables = {}
    for market, beginning in STARTS.items():
        rows, offset = [], 0
        for _ in range(21):
            params = {"start": start or beginning, "limit": 500, "offset": offset}
            if end:
                params["end"] = end
            page = fetch(
                market, params, market_workbook=market_workbook, model_only=model_only, wind=wind
            )
            rows.extend(page["rows"])
            following = page["next_offset"]
            if following is None:
                break
            if not isinstance(following, int) or following <= offset or following > 10000:
                raise ValueError("Invalid or oversized pagination; narrow the interval")
            offset = following
        else:
            raise ValueError("Export exceeds the bounded query surface")
        if len({r["issue_id"] for r in rows}) != len(rows):
            raise ValueError("Duplicate issuance identity; no partial export written")
        tables[market] = rows
    return {"model_key": "new-issue-return", "info": info, "tables": tables}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=date.fromisoformat)
    parser.add_argument("--end", type=date.fromisoformat)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--market-workbook", type=Path)
    parser.add_argument("--model-only", action="store_true")
    args = parser.parse_args()
    if args.start and args.end and args.start > args.end:
        parser.error("start must not exceed end")
    result = export_tables(
        str(args.start) if args.start else None,
        str(args.end) if args.end else None,
        market_workbook=args.market_workbook,
        model_only=args.model_only,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, allow_nan=False), encoding="utf-8"
    )
    print(args.output.resolve())


if __name__ == "__main__":
    main()
