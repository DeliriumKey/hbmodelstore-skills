"""COM helpers reused from wind-excel-backfill/scripts/collect_holdings.py."""

import json
import os
import time


def write_json(path, value):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    for attempt in range(40):
        try:
            os.replace(temp, path)
            return
        except PermissionError as error:
            if getattr(error, "winerror", None) not in (5, 32, 33) or attempt == 39:
                raise
            time.sleep(0.05)


def read_excel_value(read, pump, deadline):
    while True:
        try:
            return read()
        except Exception as error:
            if getattr(error, "hresult", None) not in (-2147418111, -2147417846):
                raise
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise RuntimeError("Excel rejected reads until response deadline") from error
            pump(min(0.3, remaining))


def finish_excel_process(handle, pid, event):
    import win32api
    import win32event
    import win32process

    try:
        forced = False
        if win32event.WaitForSingleObject(handle, 5000) == 258:
            win32process.TerminateProcess(handle, 0)
            forced = True
        if win32event.WaitForSingleObject(handle, 10000) != 0:
            raise RuntimeError(f"Owned Excel process did not exit: {pid}")
        event("excel_exited", pid=pid, forced=forced)
    finally:
        win32api.CloseHandle(handle)
