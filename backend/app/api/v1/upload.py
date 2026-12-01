import json
from pathlib import Path
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, File, UploadFile
import pandas as pd

from app.core.config import get_settings
from app.core.exceptions import DataLensError
from app.core.security import require_session, sanitize_filename
from app.models.common import AuditMetadata
from app.models.ingestion import (
    CommitItemOption,
    CommitUploadRequest,
    CommitUploadResponse,
    InspectedSourceItem,
    InspectUploadResponse,
    LoadedTableSummary,
)
from app.services.ingestion.normalizer import detect_date_ambiguities, normalize_dataframe
from app.services.ingestion.parsers import (
    detect_delimiter,
    detect_encoding,
    extract_zip_member,
    inspect_excel_sheets,
    list_supported_zip_members,
    parse_delimited_raw,
    parse_excel_sheet,
    parse_json_raw,
    parse_parquet_raw,
    read_text_sample_lines,
)
from app.services.ingestion.session_store import get_session_paths, save_table_to_session
from app.services.ingestion.validator import validate_extension_and_magic, validate_file_size

router = APIRouter(prefix="/upload", tags=["upload"])


async def _stream_upload_to_raw(upload: UploadFile, dest_path: Path, original_name: str) -> int:
    """Stream uploaded file in 1 MB chunks to enforce size limits before loading into memory."""
    settings = get_settings()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    total_written = 0

    with dest_path.open("wb") as out_file:
        while True:
            chunk = await upload.read(1024 * 1024)
            if not chunk:
                break
            total_written += len(chunk)
            if total_written > max_bytes:
                out_file.close()
                dest_path.unlink(missing_ok=True)
                raise DataLensError(
                    f"'{original_name}' exceeds the {settings.max_upload_mb} MB per-file upload limit.",
                    status_code=413,
                    code="file_too_large",
                )
            out_file.write(chunk)

    validate_file_size(total_written, original_name)
    return total_written


@router.post("/inspect", response_model=InspectUploadResponse)
async def inspect_uploads(
    files: list[UploadFile] = File(...),
    session: dict = Depends(require_session),
) -> InspectUploadResponse:
    """Validate uploaded files (magic bytes + size) and inspect sheets, archives, and date ambiguities."""
    if not files:
        raise DataLensError("Please select at least one file to upload.", status_code=400, code="no_files")

    session_id = session["session_id"]
    paths = get_session_paths(session_id)
    staged_upload_id = f"stg_{uuid.uuid4().hex[:12]}"

    # Enforce session storage budget
    settings = get_settings()
    existing_bytes = sum(p.stat().st_size for p in paths["base"].rglob("*") if p.is_file())
    max_session_bytes = settings.max_session_mb * 1024 * 1024

    inspected_items: list[InspectedSourceItem] = []
    manifest_items: list[dict] = []

    for upload in files:
        original_name = upload.filename or "uploaded_file"
        safe_name = sanitize_filename(original_name)
        item_id = f"itm_{uuid.uuid4().hex[:10]}"
        raw_path = paths["raw"] / f"{item_id}_{safe_name}"

        size_bytes = await _stream_upload_to_raw(upload, raw_path, original_name)
        if existing_bytes + size_bytes > max_session_bytes:
            raw_path.unlink(missing_ok=True)
            raise DataLensError(
                f"Session storage would exceed the {settings.max_session_mb} MB limit. Clear unused tables in Settings.",
                status_code=413,
                code="session_limit_exceeded",
            )
        existing_bytes += size_bytes

        try:
            fmt = validate_extension_and_magic(raw_path, original_name)
        except Exception:
            raw_path.unlink(missing_ok=True)
            raise

        encoding: Optional[str] = None
        delimiter: Optional[str] = None
        sheets: list[str] = []
        archive_files: list[str] = []
        suggested_header_row = 0
        date_ambiguities = []
        warnings: list[str] = []

        if fmt in {"csv", "tsv", "txt"}:
            encoding = detect_encoding(raw_path)
            lines = read_text_sample_lines(raw_path, encoding, max_lines=25)
            delimiter = detect_delimiter(lines, fmt)
            sample_df, suggested_header_row = parse_delimited_raw(raw_path, encoding, delimiter)
            date_ambiguities = detect_date_ambiguities(sample_df.head(200))
            if suggested_header_row > 0:
                warnings.append(
                    f"Detected {suggested_header_row} leading title/blank row(s) before column headers."
                )

        elif fmt in {"xlsx", "xls", "xlsm"}:
            sheets = inspect_excel_sheets(raw_path, fmt)
            first_df, suggested_header_row, merged = parse_excel_sheet(raw_path, fmt, sheets[0])
            date_ambiguities = detect_date_ambiguities(first_df.head(200))
            if merged:
                warnings.append("Detected merged cells in the first sheet; spans will be forward-filled.")

        elif fmt == "zip":
            archive_files = list_supported_zip_members(raw_path)

        elif fmt == "json":
            encoding = detect_encoding(raw_path)
            sample_df = parse_json_raw(raw_path)
            date_ambiguities = detect_date_ambiguities(sample_df.head(200))

        elif fmt == "parquet":
            sample_df = parse_parquet_raw(raw_path)
            date_ambiguities = detect_date_ambiguities(sample_df.head(200))

        inspected_items.append(
            InspectedSourceItem(
                item_id=item_id,
                filename=original_name,
                size_bytes=size_bytes,
                detected_format=fmt,  # type: ignore[arg-type]
                encoding=encoding,
                delimiter=delimiter,
                sheets=sheets,
                archive_files=archive_files,
                suggested_header_row=suggested_header_row,
                date_ambiguities=date_ambiguities,
                warnings=warnings,
            )
        )
        manifest_items.append(
            {
                "item_id": item_id,
                "filename": original_name,
                "raw_path": str(raw_path),
                "format": fmt,
                "encoding": encoding,
                "delimiter": delimiter,
                "sheets": sheets,
                "archive_files": archive_files,
                "suggested_header_row": suggested_header_row,
            }
        )

    manifest_path = paths["staged"] / f"{staged_upload_id}.json"
    manifest_path.write_text(json.dumps(manifest_items, indent=2), encoding="utf-8")

    return InspectUploadResponse(
        session_id=session_id,
        staged_upload_id=staged_upload_id,
        items=inspected_items,
    )


def _commit_single_file(
    session_id: str,
    file_path: Path,
    fmt: str,
    display_base: str,
    source_filename: str,
    option: CommitItemOption,
    encoding: Optional[str] = None,
    delimiter: Optional[str] = None,
) -> list[LoadedTableSummary]:
    """Parse, normalize, and store one file (or selected Excel sheets) into session Parquet."""
    created: list[LoadedTableSummary] = []

    if fmt in {"csv", "tsv", "txt"}:
        enc = encoding or detect_encoding(file_path)
        if delimiter is None:
            lines = read_text_sample_lines(file_path, enc, max_lines=25)
            delim = detect_delimiter(lines, fmt)
        else:
            delim = delimiter
        raw_df, header_idx = parse_delimited_raw(file_path, enc, delim, header_row=option.header_row)
        norm_df, hints, logs = normalize_dataframe(raw_df, date_order=option.date_order)
        warnings = []
        if header_idx > 0:
            warnings.append(f"Skipped {header_idx} leading non-header row(s).")
        created.append(
            save_table_to_session(
                session_id=session_id,
                df=norm_df,
                raw_df=raw_df,
                display_name=Path(display_base).stem,
                source_filename=source_filename,
                source_format=fmt,
                physical_hints=hints,
                changelog=logs,
                warnings=warnings,
            )
        )

    elif fmt in {"xlsx", "xls", "xlsm"}:
        available_sheets = inspect_excel_sheets(file_path, fmt)
        selected = [s for s in option.selected_sheets if s in available_sheets] or [available_sheets[0]]
        frames_to_combine: list[pd.DataFrame] = []

        for sheet in selected:
            raw_df, header_idx, merged = parse_excel_sheet(
                file_path, fmt, sheet, header_row=option.header_row
            )
            if option.load_sheets_separately or len(selected) == 1:
                norm_df, hints, logs = normalize_dataframe(raw_df, date_order=option.date_order)
                warnings = []
                if merged:
                    warnings.append(f"Unmerged and forward-filled merged cells in '{sheet}'.")
                if header_idx > 0:
                    warnings.append(f"Skipped {header_idx} leading non-header row(s).")
                tbl_name = (
                    f"{Path(display_base).stem} ({sheet})"
                    if len(available_sheets) > 1
                    else Path(display_base).stem
                )
                created.append(
                    save_table_to_session(
                        session_id=session_id,
                        df=norm_df,
                        raw_df=raw_df,
                        display_name=tbl_name,
                        source_filename=source_filename,
                        source_format=fmt,
                        physical_hints=hints,
                        changelog=logs,
                        warnings=warnings,
                    )
                )
            else:
                raw_df["__source_sheet"] = sheet
                frames_to_combine.append(raw_df)

        if frames_to_combine and not option.load_sheets_separately:
            combined_raw = pd.concat(frames_to_combine, ignore_index=True)
            norm_df, hints, logs = normalize_dataframe(combined_raw, date_order=option.date_order)
            created.append(
                save_table_to_session(
                    session_id=session_id,
                    df=norm_df,
                    raw_df=combined_raw,
                    display_name=f"{Path(display_base).stem} (Combined)",
                    source_filename=source_filename,
                    source_format=fmt,
                    physical_hints=hints,
                    changelog=logs,
                )
            )

    elif fmt == "json":
        raw_df = parse_json_raw(file_path)
        norm_df, hints, logs = normalize_dataframe(raw_df, date_order=option.date_order)
        created.append(
            save_table_to_session(
                session_id=session_id,
                df=norm_df,
                raw_df=raw_df,
                display_name=Path(display_base).stem,
                source_filename=source_filename,
                source_format=fmt,
                physical_hints=hints,
                changelog=logs,
            )
        )

    elif fmt == "parquet":
        raw_df = parse_parquet_raw(file_path)
        norm_df, hints, logs = normalize_dataframe(raw_df, date_order=option.date_order)
        created.append(
            save_table_to_session(
                session_id=session_id,
                df=norm_df,
                raw_df=raw_df,
                display_name=Path(display_base).stem,
                source_filename=source_filename,
                source_format=fmt,
                physical_hints=hints,
                changelog=logs,
            )
        )

    return created


@router.post("/commit", response_model=CommitUploadResponse)
def commit_uploads(
    payload: CommitUploadRequest,
    session: dict = Depends(require_session),
) -> CommitUploadResponse:
    """Parse, normalize, and store inspected upload files into session Parquet tables."""
    session_id = session["session_id"]
    paths = get_session_paths(session_id)
    manifest_path = paths["staged"] / f"{payload.staged_upload_id}.json"
    if not manifest_path.exists():
        raise DataLensError(
            "Staged upload manifest not found or already committed. Please upload again.",
            status_code=404,
            code="staged_upload_not_found",
        )

    manifest_items: list[dict] = json.loads(manifest_path.read_text(encoding="utf-8"))
    options_by_id = {opt.item_id: opt for opt in payload.options}

    committed_tables: list[LoadedTableSummary] = []
    for item in manifest_items:
        item_id = item["item_id"]
        opt = options_by_id.get(item_id, CommitItemOption(item_id=item_id))
        raw_path = Path(item["raw_path"])
        fmt = item["format"]

        if fmt == "zip":
            available_members = item.get("archive_files", [])
            chosen_members = [
                m for m in opt.selected_archive_files if m in available_members
            ] or available_members
            extract_dir = paths["staged"] / f"{payload.staged_upload_id}_{item_id}"
            for member in chosen_members:
                extracted_path = extract_zip_member(raw_path, member, extract_dir)
                inner_fmt = validate_extension_and_magic(extracted_path, member)
                committed_tables.extend(
                    _commit_single_file(
                        session_id=session_id,
                        file_path=extracted_path,
                        fmt=inner_fmt,
                        display_base=Path(member).name,
                        source_filename=f"{item['filename']}::{member}",
                        option=opt,
                    )
                )
        else:
            committed_tables.extend(
                _commit_single_file(
                    session_id=session_id,
                    file_path=raw_path,
                    fmt=fmt,
                    display_base=item["filename"],
                    source_filename=item["filename"],
                    option=opt,
                    encoding=item.get("encoding"),
                    delimiter=item.get("delimiter"),
                )
            )

    manifest_path.unlink(missing_ok=True)
    total_rows = sum(t.row_count for t in committed_tables)

    return CommitUploadResponse(
        tables=committed_tables,
        meta=AuditMetadata(
            session_id=session_id,
            table_id=committed_tables[0].table_id if committed_tables else None,
            rows_used=total_rows,
            total_rows=total_rows,
            columns_used=[c.name for t in committed_tables for c in t.columns],
            calculation_description=(
                f"Ingested and normalized {len(committed_tables)} table(s) into ephemeral Parquet storage."
            ),
            is_demo_data=False,
        ),
    )
