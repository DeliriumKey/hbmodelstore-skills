"""Generic WSS/WSD/WSET through desktop Excel; no WindPy or model-specific fields.

Windows execution needs pywin32, a logged-in desktop and the Wind Excel add-in.
Saved results are plain records: XLSX row 1 headers, row 2 onward data.
"""

import argparse
import gc
import json
import math
import re
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from .wind_excel_common import finish_excel_process, read_excel_value

NA_CELL = -2146826246
FATAL = (
    "40522017",
    "限额",
    "超限",
    "额度",
    "quota",
    "exceeded",
    "未登录",
    "请登录",
    "未连接",
    "无权限",
    "权限不足",
    "参数错误",
    "#name?",
    "#value!",
    "#ref!",
    "#spill!",
)


def vector(value):
    result = value.split(",") if isinstance(value, str) else list(value or [])
    if not result or any(not isinstance(v, str) or not v.strip() for v in result):
        raise ValueError("Codes and fields must be nonempty string lists")
    if len(set(result)) != len(result):
        raise ValueError("Duplicate code or field")
    return result


def normalize(request):
    family = request["family"].lower()
    if family not in {"wss", "wsd", "wset"}:
        raise ValueError("Use wss, wsd or wset")
    fields = vector(request["fields"])
    if any(not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", f) for f in fields):
        raise ValueError("Invalid Wind field name")
    options = dict(request.get("options") or {})
    if any(k.lower() in {"rows", "cols", "field"} for k in options):
        raise ValueError("Supply fields separately; output shape is read from Wind")
    result = {"family": family, "fields": fields, "options": options}
    if family == "wset":
        dataset = request.get("dataset", "")
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", dataset):
            raise ValueError("WSET needs a dataset name")
        result["dataset"] = dataset
    else:
        codes = vector(request["codes"])
        if any(not re.fullmatch(r"[A-Za-z0-9!.]+", code) for code in codes):
            raise ValueError("Use complete Wind codes")
        result["codes"] = codes
        if family == "wsd":
            start, end = (date.fromisoformat(request[k]).isoformat() for k in ("start", "end"))
            if start > end:
                raise ValueError("Start is after end")
            if len(codes) > 1 and len(fields) > 1:
                raise ValueError(
                    "WSD supports one code with many fields, or many codes with one field"
                )
            result.update(start=start, end=end)
    return result


def excel_arg(value):
    value = str(value)
    return "&".join(
        '"' + value[i : i + 240].replace('"', '""') + '"' for i in range(0, max(len(value), 1), 240)
    )


def formula_for(request):
    request = normalize(request)
    family = request["family"]
    args = (
        [request["dataset"]]
        if family == "wset"
        else [",".join(request["codes"]), ",".join(request["fields"])]
    )
    if family == "wsd":
        args += [request["start"], request["end"]]
    args += [f"{key}={value}" for key, value in request["options"].items()]
    if family == "wset":
        args += ["field=" + ",".join(request["fields"])]
    return "=@" + family + "(" + ",".join(excel_arg(arg) for arg in args) + ")"


def scalar(value):
    if value in (None, "", "#N/A", NA_CELL):
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    if (
        isinstance(value, (float, int))
        and not isinstance(value, bool)
        and (not math.isfinite(value) or -2146827000 < value < -2146825000)
    ):
        raise ValueError(f"Excel error cell: {value}")
    return value


def excel_day(value):
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, (int, float)):
        if not math.isfinite(value) or value != int(value):
            raise ValueError("Invalid Excel date")
        return (date(1899, 12, 30) + timedelta(days=value)).isoformat()
    return date.fromisoformat(str(value).replace("/", "-")[:10]).isoformat()


def parse_grid(request, grid):
    request = normalize(request)
    family, fields = request["family"], request["fields"]
    if family == "wset":
        if any(len(row) != len(fields) for row in grid):
            raise ValueError("WSET result columns do not match requested fields")
        return [dict(zip(fields, map(scalar, row), strict=True)) for row in grid]
    codes = request["codes"]
    if family == "wss":
        if len(grid) != len(codes) or any(len(row) != len(fields) for row in grid):
            raise ValueError("WSS result shape does not match codes and fields")
        return [
            {"code": code, **dict(zip(fields, map(scalar, row), strict=True))}
            for code, row in zip(codes, grid, strict=True)
        ]
    rows, days = [], []
    for values in grid:
        day = excel_day(values[0])
        if not request["start"] <= day <= request["end"] or day in days:
            raise ValueError("Unexpected or duplicate WSD date")
        days.append(day)
        if len(codes) == 1:
            if len(values) != len(fields) + 1:
                raise ValueError("WSD field shape mismatch")
            rows.append(
                {
                    "date": day,
                    "code": codes[0],
                    **dict(zip(fields, map(scalar, values[1:]), strict=True)),
                }
            )
        else:
            if len(values) != len(codes) + 1:
                raise ValueError("WSD code shape mismatch")
            rows.extend(
                {"date": day, "code": code, fields[0]: scalar(value)}
                for code, value in zip(codes, values[1:], strict=True)
            )
    if days != sorted(days):
        raise ValueError("WSD dates are not ascending")
    return rows


class WindExcel:
    """Own one Excel process; each query gets a fresh workbook to avoid stale spills."""

    def __init__(self, *, timeout=120, max_cells=50000):
        self.timeout, self.max_cells = timeout, max_cells
        self.excel = self.handle = self.pid = None

    def pump(self, seconds):
        import pythoncom

        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            pythoncom.PumpWaitingMessages()
            time.sleep(0.05)

    def __enter__(self):
        import pythoncom
        import win32api
        import win32com.client
        import win32process

        pythoncom.CoInitialize()
        try:
            before = set(win32process.EnumProcesses())
            self.excel = win32com.client.DispatchEx("Excel.Application")
            _, self.pid = win32process.GetWindowThreadProcessId(self.excel.Hwnd)
            if self.pid in before:
                self.excel = None
                raise RuntimeError("Excel process is not owned by this task")
            self.handle = win32api.OpenProcess(0x00100001, False, self.pid)
            self.excel.Visible = True
            self.excel.DisplayAlerts = False
            addin = self.excel.COMAddIns.Item("WDF.Addin")
            if not addin.Connect:
                addin.Connect = True
            if not addin.Connect:
                raise RuntimeError("Wind Excel add-in is unavailable")
            addin = None
            self.pump(3)
            return self
        except Exception:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, *_):
        import pythoncom

        try:
            if self.excel is not None:
                self.excel.Quit()
        finally:
            self.excel = None
            gc.collect()
            pythoncom.CoUninitialize()
            if self.handle is not None:
                finish_excel_process(self.handle, self.pid, lambda *a, **k: None)
                self.handle = None

    def query(self, request):
        request = normalize(request)
        formula = formula_for(request)
        book = self.excel.Workbooks.Add()
        sheet = anchor = None
        try:
            sheet = book.Worksheets(1)
            anchor = sheet.Range("A1")
            anchor.Formula2 = formula
            deadline = time.monotonic() + self.timeout
            previous, stable_since = None, time.monotonic()
            while time.monotonic() < deadline:
                self.pump(0.3)
                actual = read_excel_value(lambda: str(anchor.Formula2 or ""), self.pump, deadline)
                text = read_excel_value(lambda: str(anchor.Text or ""), self.pump, deadline)
                if any(term in text.lower() for term in FATAL):
                    raise RuntimeError("Wind Excel: " + text)
                if "fetch" in text.lower():
                    previous = None
                    continue
                if not actual.lstrip("=@").startswith(formula[2:-1]):
                    raise ValueError("Wind formula identity changed")
                empty = text.strip() == "无数据"
                shape = re.search(r"cols=(\d+);rows=(\d+)", actual)
                if empty:
                    values = ()
                else:
                    if not shape:
                        if (
                            request["family"] != "wss"
                            or len(request["codes"]) * len(request["fields"]) != 1
                            or not text
                        ):
                            continue
                        cols = count = 1
                    else:
                        cols, count = map(int, shape.groups())
                    if not 1 <= cols * count <= self.max_cells:
                        raise ValueError("Wind result exceeds the requested read bound")
                    values = read_excel_value(
                        lambda count=count, cols=cols: (
                            sheet.Range(sheet.Cells(1, 1), sheet.Cells(count, cols)).Value2
                        ),
                        self.pump,
                        deadline,
                    )
                    if cols == count == 1:
                        values = ((values,),)
                    if any("fetch" in str(v).lower() for row in values for v in row):
                        previous = None
                        continue
                state = (actual, values, empty)
                if state != previous:
                    previous, stable_since = state, time.monotonic()
                    continue
                if time.monotonic() - stable_since < 0.6:
                    continue
                rows = [] if empty else parse_grid(request, values)
                return {
                    "source": "wind_excel",
                    "request": request,
                    "formula": actual,
                    "no_data": empty,
                    "rows": rows,
                }
            raise TimeoutError("Wind Excel timed out; the formula was not resubmitted")
        finally:
            anchor = sheet = None
            book.Close(SaveChanges=False)
            book = None

    def save_records(self, path, rows, columns=None, sheet_name="数据"):
        """Save values, not live formulas, so any Agent can read the workbook."""
        path = Path(path).resolve()
        if path.exists():
            raise FileExistsError(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        columns = columns or list(rows[0] if rows else [])
        if not columns:
            raise ValueError("Empty results need explicit columns")
        book = self.excel.Workbooks.Add()
        sheet = target = None
        try:
            sheet = book.Worksheets(1)
            sheet.Name = sheet_name
            values = [tuple(columns)] + [tuple(row.get(k) for k in columns) for row in rows]
            target = sheet.Range(sheet.Cells(1, 1), sheet.Cells(len(values), len(columns)))
            # Keep decimal/date/code strings as returned, instead of letting Excel
            # coerce them to 15-digit numbers or reinterpret them as formulas.
            target.NumberFormat = "@"
            target.Value2 = tuple(values)
            book.SaveAs(str(path), FileFormat=51)
        finally:
            target = sheet = None
            book.Close(SaveChanges=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--request",
        type=Path,
        required=True,
        help="JSON with family, fields, codes/dataset and options",
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--xlsx", type=Path, help="Optional header-first values workbook")
    parser.add_argument("--formula-only", action="store_true")
    args = parser.parse_args()
    request = json.loads(args.request.read_text(encoding="utf-8-sig"))
    if args.formula_only:
        print(formula_for(request))
        return
    with WindExcel() as wind:
        result = wind.query(request)
        if args.xlsx:
            wind.save_records(
                args.xlsx,
                result["rows"],
                columns=list(result["rows"][0]) if result["rows"] else request["fields"],
            )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
