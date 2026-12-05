"""Read saved values from a header-first workbook without opening Excel."""

import re
from datetime import date, timedelta
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def read_records(path, sheet_name, required):
    if Path(path).stat().st_size > 16 * 1024 * 1024:
        raise ValueError("Workbook exceeds 16 MB")
    with ZipFile(path) as archive:
        if sum(item.file_size for item in archive.infolist()) > 64 * 1024 * 1024:
            raise ValueError("Uncompressed workbook exceeds 64 MB")
        strings = []
        if "xl/sharedStrings.xml" in archive.namelist():
            strings = [
                "".join(si.itertext())
                for si in ET.fromstring(archive.read("xl/sharedStrings.xml")).findall("s:si", NS)
            ]
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        sheet = next(
            (s for s in workbook.findall("s:sheets/s:sheet", NS) if s.get("name") == sheet_name),
            None,
        )
        if sheet is None:
            raise ValueError(f"Missing {sheet_name} sheet")
        relation = sheet.get(
            "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
        )
        links = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        target = next(s.get("Target") for s in links if s.get("Id") == relation)
        target = target.lstrip("/") if target.startswith("/") else "xl/" + target
        if ".." in target.split("/"):
            raise ValueError("Invalid worksheet path")
        data = ET.fromstring(archive.read(target)).findall("s:sheetData/s:row", NS)
        if not data or data[0].get("r") != "1" or len(data) > 10501:
            raise ValueError("Use row 1 headers and at most 10500 data rows")

        def cells(row):
            result = {}
            for cell in row.findall("s:c", NS):
                column = re.sub(r"\d+", "", cell.get("r", ""))
                kind, raw = cell.get("t", "n"), cell.findtext("s:v", None, NS)
                if kind == "e" or cell.find("s:f", NS) is not None and raw is None:
                    raise ValueError(f"{cell.get('r')}: refresh Excel and save first")
                if kind == "inlineStr":
                    value = "".join(cell.find("s:is", NS).itertext())
                elif kind == "s":
                    value = strings[int(raw)]
                elif kind == "b":
                    value = raw == "1"
                elif kind in {"str", "d"}:
                    value = raw
                else:
                    # Preserve numeric precision; field-specific conversion is downstream.
                    value = raw
                result[column] = value
            return result

        headers = cells(data[0])
        if len(set(headers.values())) != len(headers) or not set(required) <= set(headers.values()):
            raise ValueError("First row must contain unique required field headers")
        records = []
        prop = workbook.find("s:workbookPr", NS)
        epoch = (
            date(1904, 1, 1)
            if prop is not None and prop.get("date1904") in {"1", "true"}
            else date(1899, 12, 30)
        )
        for row in data[1:]:
            values = cells(row)
            record = {name: values.get(col) for col, name in headers.items()}
            if not any(v not in (None, "") for v in record.values()):
                continue
            for key, value in record.items():
                if (key.endswith("_date") or key in {"period_start", "period_end"}) and value \
                        and re.fullmatch(r"\d+(?:\.0+)?", str(value)):
                    record[key] = (epoch + timedelta(days=int(float(value)))).isoformat()
            records.append(record)
        return records
