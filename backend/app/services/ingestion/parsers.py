import csv
import json
from pathlib import Path
from typing import Any, Optional
import zipfile

import chardet
import openpyxl
import pandas as pd
import pyarrow.parquet as pq
import xlrd

from app.core.exceptions import DataLensError


DELIMITERS = [",", ";", "\t", "|"]


def detect_encoding(file_path: Path) -> str:
    """Detect text file encoding, preferring valid UTF-8 before legacy single-byte encodings."""
    with file_path.open("rb") as fh:
        sample = fh.read(65536)

    if sample.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    if sample.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"

    try:
        sample.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        pass

    result = chardet.detect(sample)
    encoding = (result.get("encoding") or "cp1252").lower()
    return encoding


def read_text_sample_lines(file_path: Path, encoding: str, max_lines: int = 30) -> list[str]:
    """Read leading non-empty lines with a safe encoding fallback chain."""
    if encoding == "utf-16":
        chain = ["utf-16", "utf-8-sig", "utf-8", "cp1252", "latin-1"]
    else:
        chain = ["utf-8-sig", "utf-8", encoding, "cp1252", "latin-1"]
    seen: set[str] = set()
    for enc in chain:
        if enc in seen:
            continue
        seen.add(enc)
        try:
            with file_path.open("r", encoding=enc) as fh:
                lines: list[str] = []
                for _ in range(max_lines):
                    line = fh.readline()
                    if not line:
                        break
                    lines.append(line)
                return lines
        except UnicodeDecodeError:
            continue
    raise DataLensError(
        f"Unable to decode '{file_path.name}' as text.",
        status_code=400,
        code="encoding_error",
    )


def detect_delimiter(lines: list[str], fmt: str) -> str:
    """Detect delimiter across comma, semicolon, pipe, and tab."""
    if fmt == "tsv":
        return "\t"

    non_empty = [ln for ln in lines if ln.strip()]
    if not non_empty:
        return ","

    sample_text = "".join(non_empty[:20])
    try:
        dialect = csv.Sniffer().sniff(sample_text, delimiters="".join(DELIMITERS))
        if dialect.delimiter in DELIMITERS:
            return dialect.delimiter
    except csv.Error:
        pass

    # Fallback: score consistency across candidate delimiters
    best_delim = ","
    best_score = -1.0
    for delim in DELIMITERS:
        counts = [ln.count(delim) for ln in non_empty[:15]]
        avg = sum(counts) / len(counts)
        if avg <= 0:
            continue
        variance = sum((c - avg) ** 2 for c in counts) / len(counts)
        score = avg / (1.0 + variance)
        if score > best_score:
            best_score = score
            best_delim = delim
    return best_delim


def detect_header_row_from_rows(rows: list[list[Any]]) -> int:
    """Heuristically pick the header row index (0-based) skipping title/blank rows."""
    if not rows:
        return 0

    best_idx = 0
    best_score = -1.0
    scan_limit = min(len(rows), 25)
    for idx in range(scan_limit):
        row = rows[idx]
        non_null = [str(cell).strip() for cell in row if cell is not None and str(cell).strip() != ""]
        if len(non_null) <= 1 and idx < scan_limit - 1:
            # Title banner or blank row
            continue

        alpha_tokens = sum(1 for val in non_null if any(ch.isalpha() for ch in val))
        unique_ratio = len(set(non_null)) / max(len(non_null), 1)
        # Prefer wider rows with text labels and distinct column headers
        score = len(non_null) * 2.0 + alpha_tokens * 1.5 + unique_ratio * 2.0 - idx * 0.05
        if score > best_score:
            best_score = score
            best_idx = idx
    return best_idx


def inspect_excel_sheets(file_path: Path, fmt: str) -> list[str]:
    """Return worksheet names, raising friendly errors for password-protected workbooks."""
    try:
        if fmt in {"xlsx", "xlsm"}:
            wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
            try:
                sheets = list(wb.sheetnames)
            finally:
                wb.close()
            if not sheets:
                raise DataLensError(
                    f"Workbook '{file_path.name}' has no worksheets.",
                    status_code=400,
                    code="empty_workbook",
                )
            return sheets
        else:
            book = xlrd.open_workbook(str(file_path), on_demand=True)
            try:
                sheets = list(book.sheet_names())
            finally:
                book.release_resources()
            return sheets
    except xlrd.XLRDError as exc:
        msg = str(exc).lower()
        if "encrypted" in msg or "password" in msg:
            raise DataLensError(
                f"'{file_path.name}' is password-protected. Please decrypt it and upload again.",
                status_code=400,
                code="password_protected_file",
            ) from exc
        raise DataLensError(
            f"Could not read Excel file '{file_path.name}': {exc}",
            status_code=400,
            code="corrupt_file",
        ) from exc
    except DataLensError:
        raise
    except Exception as exc:
        raise DataLensError(
            f"'{file_path.name}' could not be opened as an Excel workbook. It may be corrupted or encrypted.",
            status_code=400,
            code="corrupt_file",
        ) from exc


def list_supported_zip_members(file_path: Path) -> list[str]:
    """List supported tabular files inside a ZIP archive (excluding __MACOSX/hidden files)."""
    supported_exts = {".csv", ".tsv", ".txt", ".xlsx", ".xls", ".xlsm", ".json", ".parquet"}
    members: list[str] = []
    with zipfile.ZipFile(file_path, "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            if info.flag_bits & 0x1:
                raise DataLensError(
                    f"ZIP archive '{file_path.name}' is password-protected.",
                    status_code=400,
                    code="password_protected_file",
                )
            name = info.filename
            if name.startswith("__MACOSX/") or Path(name).name.startswith("."):
                continue
            if Path(name).suffix.lower() in supported_exts:
                members.append(name)
    if not members:
        raise DataLensError(
            f"ZIP archive '{file_path.name}' contains no supported tabular files (CSV, Excel, JSON, Parquet).",
            status_code=400,
            code="empty_archive",
        )
    return members


def parse_delimited_raw(
    file_path: Path,
    encoding: str,
    delimiter: str,
    header_row: Optional[int] = None,
) -> tuple[pd.DataFrame, int]:
    """Parse CSV/TSV/TXT into raw string DataFrame using detected or overridden header row."""
    sample_lines = read_text_sample_lines(file_path, encoding, max_lines=25)
    parsed_sample: list[list[str]] = []
    for line in sample_lines:
        row = next(csv.reader([line], delimiter=delimiter), [])
        parsed_sample.append(row)

    chosen_header = header_row if header_row is not None else detect_header_row_from_rows(parsed_sample)

    if encoding == "utf-16":
        chain = ["utf-16", "utf-8-sig", "utf-8", "cp1252", "latin-1"]
    else:
        chain = ["utf-8-sig", "utf-8", encoding, "cp1252", "latin-1"]
    last_err: Optional[Exception] = None
    for enc in dict.fromkeys(chain):
        try:
            # Read without forcing header first when header_row > 0 so irregular top rows don't break column counts
            with file_path.open("r", encoding=enc, newline="") as fh:
                reader = csv.reader(fh, delimiter=delimiter)
                all_rows = list(reader)
            if not all_rows or chosen_header >= len(all_rows):
                raise DataLensError(
                    f"'{file_path.name}' does not contain usable tabular rows.",
                    status_code=400,
                    code="empty_table",
                )
            raw_headers = all_rows[chosen_header]
            data_rows = all_rows[chosen_header + 1 :]
            max_cols = max([len(raw_headers)] + [len(r) for r in data_rows[:200]], default=len(raw_headers))
            padded_headers = [
                raw_headers[i] if i < len(raw_headers) else "" for i in range(max_cols)
            ]
            padded_rows = [
                (r + [""] * (max_cols - len(r)))[:max_cols] for r in data_rows
            ]
            df = pd.DataFrame(padded_rows, columns=padded_headers)
            return df, chosen_header
        except UnicodeDecodeError as exc:
            last_err = exc
            continue
        except DataLensError:
            raise
        except Exception as exc:
            raise DataLensError(
                f"Failed to parse '{file_path.name}': {exc}",
                status_code=400,
                code="parse_error",
            ) from exc

    raise DataLensError(
        f"Could not decode '{file_path.name}': {last_err}",
        status_code=400,
        code="encoding_error",
    )


def parse_excel_sheet(
    file_path: Path,
    fmt: str,
    sheet_name: str,
    header_row: Optional[int] = None,
) -> tuple[pd.DataFrame, int, bool]:
    """Parse an Excel worksheet, handling merged cells and title rows cleanly."""
    merged_detected = False
    if fmt in {"xlsx", "xlsm"}:
        wb = openpyxl.load_workbook(file_path, data_only=True)
        try:
            ws = wb[sheet_name]
            if ws.merged_cells.ranges:
                merged_detected = True
                for merged_range in list(ws.merged_cells.ranges):
                    top_left_val = ws.cell(merged_range.min_row, merged_range.min_col).value
                    ws.unmerge_cells(str(merged_range))
                    for r in range(merged_range.min_row, merged_range.max_row + 1):
                        for c in range(merged_range.min_col, merged_range.max_col + 1):
                            ws.cell(r, c).value = top_left_val
            rows = [[cell for cell in row] for row in ws.iter_rows(values_only=True)]
        finally:
            wb.close()
    else:
        book = xlrd.open_workbook(str(file_path))
        try:
            sheet = book.sheet_by_name(sheet_name)
            rows = []
            for r_idx in range(sheet.nrows):
                row_vals = []
                for c_idx in range(sheet.ncols):
                    cell = sheet.cell(r_idx, c_idx)
                    if cell.ctype == xlrd.XL_CELL_DATE:
                        dt_tuple = xlrd.xldate_as_tuple(cell.value, book.datemode)
                        row_vals.append(f"{dt_tuple[0]:04d}-{dt_tuple[1]:02d}-{dt_tuple[2]:02d}")
                    else:
                        row_vals.append(cell.value)
                rows.append(row_vals)
        finally:
            book.release_resources()

    # Strip completely empty trailing/leading rows
    non_empty_rows = [r for r in rows if any(c is not None and str(c).strip() != "" for c in r)]
    if not non_empty_rows:
        raise DataLensError(
            f"Worksheet '{sheet_name}' in '{file_path.name}' is empty.",
            status_code=400,
            code="empty_table",
        )

    chosen_header = header_row if header_row is not None else detect_header_row_from_rows(non_empty_rows)
    if chosen_header >= len(non_empty_rows):
        chosen_header = 0
    headers = non_empty_rows[chosen_header]
    data_rows = non_empty_rows[chosen_header + 1 :]
    df = pd.DataFrame(data_rows, columns=headers)
    return df, chosen_header, merged_detected


def parse_json_raw(file_path: Path) -> pd.DataFrame:
    """Parse JSON records or nested objects into a flat DataFrame."""
    encoding = detect_encoding(file_path)
    text = file_path.read_text(encoding=encoding, errors="replace").strip()
    if not text:
        raise DataLensError(
            f"JSON file '{file_path.name}' is empty.",
            status_code=400,
            code="empty_file",
        )

    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        # Try NDJSON (one JSON object per line)
        records = []
        for line in text.splitlines():
            line = line.strip()
            if line:
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError as exc:
                    raise DataLensError(
                        f"'{file_path.name}' is not valid JSON or JSON Lines: {exc}",
                        status_code=400,
                        code="invalid_json",
                    ) from exc
        payload = records

    if isinstance(payload, dict):
        # Unwrap single list wrapper e.g. {"data": [...]} or {"records": [...]}
        list_keys = [k for k, v in payload.items() if isinstance(v, list)]
        if len(list_keys) == 1:
            payload = payload[list_keys[0]]
        else:
            payload = [payload]

    if not isinstance(payload, list) or len(payload) == 0:
        raise DataLensError(
            f"'{file_path.name}' does not contain tabular records.",
            status_code=400,
            code="empty_table",
        )

    df = pd.json_normalize(payload, sep=".")
    return df


def parse_parquet_raw(file_path: Path) -> pd.DataFrame:
    """Parse an Apache Parquet file cleanly."""
    try:
        table = pq.read_table(file_path)
        df = table.to_pandas()
        if df.empty and len(df.columns) == 0:
            raise DataLensError(
                f"Parquet file '{file_path.name}' contains no columns.",
                status_code=400,
                code="empty_table",
            )
        return df
    except DataLensError:
        raise
    except Exception as exc:
        raise DataLensError(
            f"Failed to read Parquet file '{file_path.name}': {exc}",
            status_code=400,
            code="corrupt_file",
        ) from exc


def extract_zip_member(zip_path: Path, member_name: str, dest_dir: Path) -> Path:
    """Safely extract a single validated member from a ZIP archive."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(member_name).name
    target = (dest_dir / safe_name).resolve()
    if dest_dir.resolve() not in target.parents:
        raise DataLensError("Unsafe archive extraction path.", status_code=400, code="unsafe_archive_path")

    with zipfile.ZipFile(zip_path, "r") as zf:
        with zf.open(member_name, "r") as src, target.open("wb") as dst:
            dst.write(src.read())
    return target
