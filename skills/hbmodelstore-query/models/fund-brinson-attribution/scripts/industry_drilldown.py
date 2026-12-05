"""Prepare an industry-to-stock presentation from an existing Brinson analysis."""

import argparse
import json
from pathlib import Path

from drilldown import period_detail, required, segment_rows
from industry_securities import industry_securities


def build_drilldown(analysis, segment=0):
    scope, periods = segment_rows(analysis, segment)
    industries = scope["drilldown"]["industries"]
    if industries["status"] != "complete":
        raise ValueError("Complete industry detail is required")
    result = []
    for row in industries["rows"]:
        market = row["market_code"]
        if market not in {"A_SHARE", "HK", "A_HK"}:
            continue
        included_markets = {"A_SHARE", "HK"} if market == "A_HK" else {market}
        holdings = industry_securities(
            analysis, row["industry_code"], standard=row["industry_standard"],
            market=market, segment=segment, top=0,
        )
        # Read the actual comparison used by each listing market. Never invent a
        # cross-market index by averaging returns, or infer one from linked sums.
        benchmarks = []
        for period in periods:
            values = {}
            for stock in period_detail(analysis, period, "securities"):
                if not stock.get("included_in_attribution"):
                    continue
                if stock["market_code"] not in included_markets:
                    continue
                if (stock.get("industry_standard"), stock.get("industry_code")) != (
                    row["industry_standard"], row["industry_code"],
                ):
                    continue
                value = required(stock.get("comparison_return"), "industry benchmark return")
                old = values.setdefault(stock["market_code"], value)
                if abs(old - value) > 1e-10:
                    raise ValueError("Inconsistent industry benchmarks within one market/period")
            benchmarks.append({
                "period_start": period["period_start"], "period_end": period["period_end"],
                "returns": values,
            })
        result.append({
            **row, "holdings": {
                key: holdings[key] for key in ("rows", "total", "excluded_records", "methods")
            }, "benchmarks": benchmarks,
        })
    return {
        "schema": "brinson-industry-drilldown-preview-v1",
        "fund_code": analysis["fund_code"], "fund_name": analysis.get("fund_name"),
        "period_start": scope["period_start"], "period_end": scope["period_end"],
        "period_count": scope["period_count"], "industries": result,
        "overview": {"segment": scope, "effect_labels": analysis["effect_labels"]},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--segment", type=int, default=0)
    args = parser.parse_args()
    if args.input.resolve() == args.output.resolve():
        parser.error("Output must not overwrite the source analysis")
    payload = build_drilldown(json.loads(args.input.read_text()), args.segment)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, allow_nan=False))
    print(json.dumps({"output": str(args.output), "industries": len(payload["industries"])}))


if __name__ == "__main__":
    main()
