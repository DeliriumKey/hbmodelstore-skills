"""Industry stock holdings over a continuous, already-classified analysis snapshot."""

import math

from drilldown import period_dates, period_detail, required, scope_info, segment_rows, stock_weights


def _close(actual, expected, label):
    if not math.isclose(actual, required(expected, label), rel_tol=1e-7, abs_tol=1e-8):
        raise ValueError(f"{label} does not reconcile: {actual} vs {expected}")


def _totals(rows):
    return {
        field: math.fsum(row[field] for row in rows)
        for field in (
            "average_holding_nav_weight",
            "average_attribution_nav_weight",
            "linked_fitted_contribution",
            "linked_selection_contribution",
        )
    }


def industry_securities(payload, industry, *, standard=None, market="A_SHARE", segment=0, top=12):
    """Keep period classifications and listing identities; never filter latest labels."""
    if not industry or market not in {"A_SHARE", "HK", "A_HK"}:
        raise ValueError("Specify an exact industry and A_SHARE, HK or A_HK market")
    if not isinstance(top, int) or not 0 <= top <= 100:
        raise ValueError("top must be 0 (all) or 1–100")
    scope, periods = segment_rows(payload, segment)
    if scope["drilldown"]["industries"]["status"] != "complete":
        raise ValueError("Complete industry drilldown is required")
    if scope["drilldown"]["securities"]["status"] != "complete":
        raise ValueError("Complete securities drilldown is required")
    identities = {
        (row["industry_standard"], row["industry_code"])
        for period in periods
        for row in period_detail(payload, period, "industries")
        if row.get("market_code") == market
        and industry in (row.get("industry_code"), row.get("industry_name"))
        and (standard is None or row.get("industry_standard") == standard)
    }
    if len(identities) != 1:
        raise ValueError("Industry must match one market/standard/code; specify --standard")
    standard, code = next(iter(identities))
    stocks, records, period_rows, excluded = {}, [], [], []
    wealth, expected_selection, expected_fitted = 1.0, 0.0, 0.0
    signatures = set()
    name = industry
    for period in periods:
        detail = payload["period_details"][period["period_end"]]
        classification = detail.get("classification") or {}
        signatures.add(
            tuple(
                classification.get(k)
                for k in ("industry_level", "merge_to_2021", "merge_hk", "mapping_version")
            )
        )
        if market == "A_HK" and not classification.get("merge_hk"):
            raise ValueError(
                "A_HK requires a merge_hk snapshot; do not merge raw industries locally"
            )
        for key in ("fund_code", "period_start", "period_end", "method_id"):
            if detail["period"].get(key) != period.get(key):
                raise ValueError(f"Period detail {key} mismatch")
        industries = period_detail(payload, period, "industries")
        if not any(
            r.get("market_code") == market and r.get("industry_standard") == standard
            for r in industries
        ):
            raise ValueError(f"{period['period_end']}: requested classification unavailable")
        industry_row = next(
            (
                r
                for r in industries
                if (r.get("market_code"), r.get("industry_standard"), r.get("industry_code"))
                == (market, standard, code)
            ),
            None,
        )
        if industry_row:
            name = industry_row.get("industry_name") or name
        selected = [
            r
            for r in period_detail(payload, period, "securities")
            if r.get("market_code") in ({"A_SHARE", "HK"} if market == "A_HK" else {market})
            and (r.get("industry_standard"), r.get("industry_code")) == (standard, code)
        ]
        fitted, selection = 0.0, 0.0
        for row in selected:
            identity = {
                "market_code": row["market_code"],
                "security_code": row["security_code"],
                "security_name": row.get("security_name") or row["security_code"],
            }
            if not row.get("included_in_attribution"):
                excluded.append(
                    {
                        **period_dates(period),
                        **identity,
                        "exclusion_reason": row.get("exclusion_reason"),
                        "holding_nav_weight": stock_weights(row)["holding_nav_weight"],
                    }
                )
                continue
            weights = stock_weights(row)
            holding = required(weights["holding_nav_weight"], "holding weight")
            weight = required(weights["attribution_nav_weight"], "attribution weight")
            absolute = required(
                row.get("actual_return_contribution"), "stock absolute contribution"
            )
            relative = required(
                row.get("excess_selection_contribution"), "stock selection contribution"
            )
            _close(
                absolute,
                weight * required(row.get("security_return"), "stock return"),
                "Stock weight/return",
            )
            _close(
                absolute - weight * required(row.get("comparison_return"), "industry return"),
                relative,
                "Stock selection",
            )
            active_factor = required(scope["link_factors"][period["period_end"]], "link factor")
            record = {
                **period_dates(period),
                **identity,
                **weights,
                "industry_standard": standard,
                "industry_code": code,
                "fitted_contribution": absolute,
                "selection_contribution": relative,
                "fitted_link_factor": wealth,
                "selection_link_factor": active_factor,
                "linked_fitted_contribution": absolute * wealth,
                "linked_selection_contribution": relative * active_factor,
            }
            records.append(record)
            key = (row["market_code"], row["security_code"])
            item = stocks.setdefault(
                key,
                {
                    **identity,
                    "average_holding_nav_weight": 0.0,
                    "average_attribution_nav_weight": 0.0,
                    "linked_fitted_contribution": 0.0,
                    "linked_selection_contribution": 0.0,
                    "observed_periods": 0,
                },
            )
            item["security_name"] = identity["security_name"]
            item["average_holding_nav_weight"] += holding / len(periods)
            item["average_attribution_nav_weight"] += weight / len(periods)
            item["linked_fitted_contribution"] += record["linked_fitted_contribution"]
            item["linked_selection_contribution"] += record["linked_selection_contribution"]
            item["observed_periods"] += 1
            fitted += absolute
            selection += relative
        if industry_row is None and selected:
            raise ValueError("Stock industry has no matching industry aggregate")
        _close(
            fitted,
            industry_row["actual_return_contribution"] if industry_row else 0,
            "Industry fitted contribution",
        )
        _close(
            selection,
            industry_row["selection_effect"] if industry_row else 0,
            "Industry selection contribution",
        )
        active_factor = required(scope["link_factors"][period["period_end"]], "link factor")
        expected_fitted += fitted * wealth
        expected_selection += selection * active_factor
        period_rows.append(
            {
                **period_dates(period),
                "fitted_contribution": fitted,
                "selection_contribution": selection,
                "fitted_link_factor": wealth,
                "selection_link_factor": active_factor,
            }
        )
        fit_return = required(period.get("fitted_portfolio_return"), "fitted portfolio return")
        if fit_return <= -1:
            raise ValueError("Fitted return must exceed -100%")
        wealth *= 1 + fit_return
    if len(signatures) != 1:
        raise ValueError("Industry classification options differ across periods")
    _close(wealth - 1, scope["fitted_portfolio_return"], "Fitted wealth path")
    rows = sorted(
        stocks.values(),
        key=lambda r: (-r["average_holding_nav_weight"], r["market_code"], r["security_code"]),
    )
    total = _totals(rows)
    _close(total["linked_fitted_contribution"], expected_fitted, "Fitted total")
    _close(total["linked_selection_contribution"], expected_selection, "Selection total")
    aggregate = next(
        (
            r
            for r in scope["drilldown"]["industries"]["rows"]
            if (r["market_code"], r["industry_standard"], r["industry_code"])
            == (market, standard, code)
        ),
        None,
    )
    if aggregate:
        _close(
            expected_selection,
            aggregate["linked_selection_contribution"],
            "Linked industry selection",
        )
    display = [{**r, "row_kind": "security"} for r in (rows[:top] if top else rows)]
    if top and len(rows) > top:
        display.append(
            {
                "security_name": "其他持仓",
                "security_code": "",
                "market_code": "",
                "row_kind": "other",
                "security_count": len(rows) - top,
                **_totals(rows[top:]),
            }
        )
    display.append(
        {
            "security_name": "已纳入持仓合计" if excluded else "行业持仓合计",
            "security_code": "",
            "market_code": "",
            "row_kind": "total",
            **total,
        }
    )
    return {
        "schema": "brinson-industry-securities-v1",
        "fund_code": payload["fund_code"],
        "fund_name": payload.get("fund_name"),
        "scope": scope_info(scope),
        "market": market,
        "industry_standard": standard,
        "industry_code": code,
        "industry_name": name,
        "classification": dict(
            zip(
                ("industry_level", "merge_to_2021", "merge_hk", "mapping_version"),
                next(iter(signatures)),
                strict=True,
            )
        ),
        "rows": rows,
        "display_rows": display,
        "total": total,
        "periods": period_rows,
        "records": records,
        "excluded_records": excluded,
        "methods": {
            "average_weight": "included period-begin disclosed NAV weights / all periods",
            "fitted_contribution": "sum(period contribution * prior fitted portfolio wealth)",
            "selection_contribution": "existing fund/benchmark Carino link factors",
            "classification": "each period's supplied industry, listing identities retained",
        },
    }
