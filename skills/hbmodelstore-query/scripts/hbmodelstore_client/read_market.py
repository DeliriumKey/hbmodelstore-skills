"""Read the saved Wind cell results from a plain, header-first XLSX, offline."""

import argparse
import json
import math
from datetime import date, datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
HEADERS = ["证券代码", "数据日期", "市场全价", "平价", "纯债价值"]


def read_market(path, expected_date=None):
    import re

    if expected_date is not None and date.fromisoformat(expected_date).isoformat() != expected_date:
        raise ValueError("Use YYYY-MM-DD")
    if Path(path).stat().st_size > 4 * 1024 * 1024:
        raise ValueError("Workbook exceeds 4 MB")
    with ZipFile(path) as archive:
        if sum(item.file_size for item in archive.infolist()) > 32 * 1024 * 1024:
            raise ValueError("Uncompressed workbook exceeds 32 MB")
        strings = []
        if "xl/sharedStrings.xml" in archive.namelist():
            strings = [
                "".join(item.itertext())
                for item in ET.fromstring(archive.read("xl/sharedStrings.xml")).findall("s:si", NS)
            ]
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        sheet = next(
            (
                item
                for item in workbook.findall("s:sheets/s:sheet", NS)
                if item.get("name") == "行情数据"
            ),
            None,
        )
        if sheet is None:
            raise ValueError("Missing 行情数据 sheet")
        relation = sheet.get(
            "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
        )
        relations = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        target = next(item.get("Target") for item in relations if item.get("Id") == relation)
        name = target.lstrip("/") if target.startswith("/") else "xl/" + target
        if ".." in name.split("/"):
            raise ValueError("Invalid workbook relation")
        sheet_xml = ET.fromstring(archive.read(name))
        values = []
        for row in sheet_xml.findall("s:sheetData/s:row", NS):
            cells = {}
            for cell in row.findall("s:c", NS):
                ref = cell.get("r", "")
                column = re.sub(r"\d+", "", ref)
                if column not in {"A", "B", "C", "D", "E"}:
                    continue
                kind = cell.get("t", "n")
                raw = cell.findtext("s:v", None, NS)
                formula = cell.find("s:f", NS)
                if kind == "e" or (formula is not None and raw is None):
                    raise ValueError(f"{ref}: refresh Wind and save before reading")
                if kind == "s":
                    value = strings[int(raw)]
                elif kind == "inlineStr":
                    value = "".join(cell.find("s:is", NS).itertext())
                elif kind in {"str", "d"}:
                    value = raw
                else:
                    value = float(raw) if raw is not None else None
                cells[column] = value
            values.append([cells.get(column) for column in "ABCDE"])
    if not values or values[0] != HEADERS:
        raise ValueError("First row must be the five market-data headers")
    rows, seen = [], set()
    for row_values in values[1:]:
        if all(value is None for value in row_values):
            continue
        code, day, *prices = row_values
        if not isinstance(code, str) or not re.fullmatch(r"\d{6}\.(SH|SZ)", code):
            raise ValueError("Invalid security code")
        if isinstance(day, (float, int)):
            epoch = (
                date(1904, 1, 1)
                if workbook.find("s:workbookPr", NS) is not None
                and workbook.find("s:workbookPr", NS).get("date1904") in {"1", "true"}
                else date(1899, 12, 30)
            )
            day = (epoch + timedelta(days=int(day))).isoformat()
        elif isinstance(day, str) and "T" in day:
            day = datetime.fromisoformat(day).date().isoformat()
        if not isinstance(day, str) or date.fromisoformat(day).isoformat() != day:
            raise ValueError("Use YYYY-MM-DD market dates")
        if expected_date is not None and day != expected_date:
            raise ValueError(f"Market date {day} does not match {expected_date}")
        if (code, day) in seen:
            raise ValueError("Duplicate security code and date")
        seen.add((code, day))
        if any(
            value is not None
            and (not isinstance(value, (float, int)) or not math.isfinite(value) or value <= 0)
            for value in prices
        ):
            raise ValueError(f"Invalid market value for {code}")
        rows.append(
            dict(
                zip(
                    [
                        "bond_code",
                        "market_date",
                        "market_price",
                        "conversion_value",
                        "pure_bond_value",
                    ],
                    [code, day, *prices],
                    strict=True,
                )
            )
        )
    if not rows or len(rows) > 2000 or not any(row["market_price"] is not None for row in rows):
        raise ValueError("Workbook needs 1—2000 rows with saved market results")
    return {"model_date": expected_date, "rows": rows}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("workbook", type=Path)
    parser.add_argument("--date", required=True)
    args = parser.parse_args()
    print(json.dumps(read_market(args.workbook, args.date), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
