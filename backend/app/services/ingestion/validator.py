from pathlib import Path
import zipfile

from app.core.config import get_settings
from app.core.exceptions import DataLensError


ALLOWED_EXTENSIONS = {
    ".csv": "csv",
    ".tsv": "tsv",
    ".txt": "txt",
    ".xlsx": "xlsx",
    ".xls": "xls",
    ".xlsm": "xlsm",
    ".json": "json",
    ".parquet": "parquet",
    ".zip": "zip",
}

BINARY_DENY_SIGNATURES: list[tuple[bytes, str]] = [
    (b"MZ", "Windows executable (.exe/.dll)"),
    (b"\x7fELF", "ELF binary"),
    (b"\x89PNG\r\n\x1a\n", "PNG image"),
    (b"\xff\xd8\xff", "JPEG image"),
    (b"GIF87a", "GIF image"),
    (b"GIF89a", "GIF image"),
    (b"%PDF-", "PDF document"),
    (b"PK\x03\x04", "ZIP/Office archive"),
    (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "OLE2 binary document"),
    (b"PAR1", "Parquet binary"),
]

ZIP_MAGIC = (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")
OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
PARQUET_MAGIC = b"PAR1"


def validate_file_size(size_bytes: int, filename: str) -> None:
    """Reject empty files and files exceeding configured upload limits."""
    settings = get_settings()
    if size_bytes == 0:
        raise DataLensError(
            f"'{filename}' is empty (0 bytes). Please upload a file containing tabular data.",
            status_code=400,
            code="empty_file",
        )
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if size_bytes > max_bytes:
        raise DataLensError(
            f"'{filename}' is {size_bytes / (1024 * 1024):.1f} MB, exceeding the {settings.max_upload_mb} MB per-file limit.",
            status_code=413,
            code="file_too_large",
        )


def validate_extension_and_magic(file_path: Path, original_name: str) -> str:
    """Validate both filename extension and binary magic bytes to block spoofing and corruption."""
    ext = Path(original_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        supported = ", ".join(sorted(ALLOWED_EXTENSIONS.keys()))
        raise DataLensError(
            f"Unsupported file format '{ext or 'unknown'}' for '{original_name}'. Supported: {supported}.",
            status_code=400,
            code="unsupported_format",
        )

    fmt = ALLOWED_EXTENSIONS[ext]
    size = file_path.stat().st_size
    validate_file_size(size, original_name)

    with file_path.open("rb") as fh:
        head = fh.read(32)
        tail = b""
        if size >= 4:
            fh.seek(-4, 2)
            tail = fh.read(4)

    if fmt in {"xlsx", "xlsm"}:
        if head.startswith(OLE2_MAGIC):
            # Encrypted OOXML workbooks are wrapped in an OLE2 EncryptedPackage container
            raise DataLensError(
                f"'{original_name}' appears to be password-protected or encrypted. Please remove the password and upload again.",
                status_code=400,
                code="password_protected_file",
            )
        if not head.startswith(ZIP_MAGIC):
            raise DataLensError(
                f"'{original_name}' does not match a valid Excel (.xlsx/.xlsm) file signature.",
                status_code=400,
                code="invalid_magic_bytes",
            )
        _verify_zip_not_corrupt(file_path, original_name)

    elif fmt == "xls":
        if not head.startswith(OLE2_MAGIC):
            raise DataLensError(
                f"'{original_name}' does not match a valid legacy Excel (.xls) file signature.",
                status_code=400,
                code="invalid_magic_bytes",
            )

    elif fmt == "parquet":
        if not (head.startswith(PARQUET_MAGIC) and tail == PARQUET_MAGIC):
            raise DataLensError(
                f"'{original_name}' is not a valid Apache Parquet file (missing PAR1 header/footer).",
                status_code=400,
                code="invalid_magic_bytes",
            )

    elif fmt == "zip":
        if not head.startswith(ZIP_MAGIC):
            raise DataLensError(
                f"'{original_name}' does not match a valid ZIP archive signature.",
                status_code=400,
                code="invalid_magic_bytes",
            )
        _verify_zip_not_corrupt(file_path, original_name)

    elif fmt in {"csv", "tsv", "txt", "json"}:
        for sig, label in BINARY_DENY_SIGNATURES:
            if head.startswith(sig):
                raise DataLensError(
                    f"'{original_name}' has a {fmt.upper()} extension but its contents look like a {label}.",
                    status_code=400,
                    code="extension_mismatch",
                )
        # Reject files with excessive NUL bytes (unless UTF-16 BOM)
        is_utf16_bom = head.startswith((b"\xff\xfe", b"\xfe\xff"))
        if not is_utf16_bom and b"\x00" in head:
            raise DataLensError(
                f"'{original_name}' contains unexpected binary null bytes for a text file.",
                status_code=400,
                code="invalid_text_file",
            )

    return fmt


def _verify_zip_not_corrupt(file_path: Path, original_name: str) -> None:
    """Verify ZIP/OOXML container integrity and guard against zip bombs, traversal, and file-count floods."""
    settings = get_settings()
    try:
        with zipfile.ZipFile(file_path, "r") as zf:
            infos = zf.infolist()
            file_infos = [
                i
                for i in infos
                if not i.is_dir()
                and not i.filename.startswith("__MACOSX/")
                and not Path(i.filename).name.startswith(".")
            ]
            # Only apply the user-archive file-count limit to .zip uploads (OOXML .xlsx has internal XML parts)
            if file_path.suffix.lower() == ".zip" and len(file_infos) > settings.max_zip_files:
                raise DataLensError(
                    f"Archive '{original_name}' contains {len(file_infos)} files, exceeding the {settings.max_zip_files}-file limit.",
                    status_code=400,
                    code="archive_too_many_files",
                )
            total_uncompressed = 0
            max_uncompressed = settings.max_session_mb * 1024 * 1024 * 2
            for info in infos:
                if ".." in Path(info.filename).parts or Path(info.filename).is_absolute():
                    raise DataLensError(
                        f"Archive '{original_name}' contains an unsafe file path.",
                        status_code=400,
                        code="unsafe_archive_path",
                    )
                total_uncompressed += info.file_size
                if total_uncompressed > max_uncompressed:
                    raise DataLensError(
                        f"Archive '{original_name}' expands beyond the maximum allowed session limit.",
                        status_code=413,
                        code="archive_too_large",
                    )
    except DataLensError:
        raise
    except zipfile.BadZipFile as exc:
        raise DataLensError(
            f"'{original_name}' appears corrupted and could not be opened as a valid archive.",
            status_code=400,
            code="corrupt_file",
        ) from exc
