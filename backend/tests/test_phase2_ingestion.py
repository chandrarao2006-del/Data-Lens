import io
import json
from pathlib import Path
import zipfile

from fastapi.testclient import TestClient
import openpyxl
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from app.core.config import get_settings
from app.core.security import sanitize_csv_cell, sanitize_dataframe_for_csv
from app.main import create_app


@pytest.fixture()
def auth_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[TestClient, str]:
    monkeypatch.setenv("METADATA_DB_PATH", str(tmp_path / "test_meta.db"))
    monkeypatch.setenv("SESSION_STORAGE_DIR", str(tmp_path / "sessions"))
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("MAX_ZIP_FILES", "5")
    get_settings.cache_clear()

    app = create_app()
    with TestClient(app) as client:
        sess = client.post("/api/v1/sessions")
        assert sess.status_code == 200
        session_id = sess.json()["session_id"]
        yield client, session_id

    get_settings.cache_clear()


def test_encoding_fallback_cp1252_and_utf16(auth_client: tuple[TestClient, str]) -> None:
    client, sid = auth_client

    # Latin-1 / CP1252 bytes (non-UTF8 characters like café and £)
    latin_bytes = "city,note,amount\nCafé,£120.50,10\nMünchen,£80.00,20\n".encode("cp1252")
    r1 = client.post(
        "/api/v1/upload/inspect",
        files={"files": ("latin.csv", latin_bytes, "text/csv")},
        headers={"X-Session-Id": sid},
    )
    assert r1.status_code == 200
    c1 = client.post(
        "/api/v1/upload/commit",
        json={"staged_upload_id": r1.json()["staged_upload_id"], "options": []},
        headers={"X-Session-Id": sid},
    )
    assert c1.status_code == 200
    assert c1.json()["tables"][0]["preview_rows"][0]["city"] == "Café"

    # UTF-16 BOM
    utf16_bytes = "name,score\nAlice,95\nBob,88\n".encode("utf-16")
    r2 = client.post(
        "/api/v1/upload/inspect",
        files={"files": ("utf16.csv", utf16_bytes, "text/csv")},
        headers={"X-Session-Id": sid},
    )
    assert r2.status_code == 200
    assert r2.json()["items"][0]["encoding"] == "utf-16"
    c2 = client.post(
        "/api/v1/upload/commit",
        json={"staged_upload_id": r2.json()["staged_upload_id"], "options": []},
        headers={"X-Session-Id": sid},
    )
    assert c2.status_code == 200
    assert c2.json()["tables"][0]["row_count"] == 2


def test_delimiter_detection_semicolon_pipe_tab(auth_client: tuple[TestClient, str]) -> None:
    client, sid = auth_client
    cases = [
        ("semi.csv", b"col_a;col_b;col_c\n1;2;3\n4;5;6\n", ";"),
        ("pipe.txt", b"col_a|col_b|col_c\n1|2|3\n4|5|6\n", "|"),
        ("tabbed.tsv", b"col_a\tcol_b\tcol_c\n1\t2\t3\n4\t5\t6\n", "\t"),
    ]
    for fname, content, expected_delim in cases:
        resp = client.post(
            "/api/v1/upload/inspect",
            files={"files": (fname, content, "text/plain")},
            headers={"X-Session-Id": sid},
        )
        assert resp.status_code == 200
        assert resp.json()["items"][0]["delimiter"] == expected_delim


def test_european_decimals_and_currency(auth_client: tuple[TestClient, str]) -> None:
    client, sid = auth_client
    csv_bytes = "item;price;margin\nA;1.234,56;15,5%\nB;€10.500,25;-2,5%\n".encode("utf-8")
    insp = client.post(
        "/api/v1/upload/inspect",
        files={"files": ("eu.csv", csv_bytes, "text/csv")},
        headers={"X-Session-Id": sid},
    )
    assert insp.status_code == 200
    comm = client.post(
        "/api/v1/upload/commit",
        json={"staged_upload_id": insp.json()["staged_upload_id"], "options": []},
        headers={"X-Session-Id": sid},
    )
    assert comm.status_code == 200
    rows = comm.json()["tables"][0]["preview_rows"]
    assert pytest.approx(rows[0]["price"], rel=1e-4) == 1234.56
    assert pytest.approx(rows[1]["price"], rel=1e-4) == 10500.25
    assert pytest.approx(rows[0]["margin"], rel=1e-4) == 0.155
    assert pytest.approx(rows[1]["margin"], rel=1e-4) == -0.025


def test_excel_serial_dates_converted(auth_client: tuple[TestClient, str]) -> None:
    client, sid = auth_client
    # 45123 -> 2023-07-16 in Excel 1900 epoch (1899-12-30 origin)
    csv_bytes = b"order_date,amount\n45123,100\n45124,200\n"
    insp = client.post(
        "/api/v1/upload/inspect",
        files={"files": ("serials.csv", csv_bytes, "text/csv")},
        headers={"X-Session-Id": sid},
    )
    assert insp.status_code == 200
    comm = client.post(
        "/api/v1/upload/commit",
        json={"staged_upload_id": insp.json()["staged_upload_id"], "options": []},
        headers={"X-Session-Id": sid},
    )
    assert comm.status_code == 200
    tbl = comm.json()["tables"][0]
    assert tbl["preview_rows"][0]["order_date"].startswith("2023-07-16")
    assert any(entry["action"] == "excel_serial_date" for entry in tbl["changelog"])


def test_messy_csv_normalization_and_percentage_storage(
    auth_client: tuple[TestClient, str],
) -> None:
    client, session_id = auth_client
    messy_csv = (
        "ACME Quarterly Report\n"
        "\n"
        "Order Date;Amount;Amount;Discount;Region;\n"
        "2024-01-15;€1.234,56;$100.00;12.5%;North;extra1\n"
        "16/01/2024;€2.000,00;$200.50;5%;N/A;extra2\n"
        "Grand Total;€3.234,56;$300.50;17.5%;;\n"
    ).encode("utf-8")

    inspect_resp = client.post(
        "/api/v1/upload/inspect",
        files={"files": ("messy.csv", messy_csv, "text/csv")},
        headers={"X-Session-Id": session_id},
    )
    assert inspect_resp.status_code == 200
    inspected = inspect_resp.json()
    assert inspected["items"][0]["delimiter"] == ";"
    assert inspected["items"][0]["suggested_header_row"] == 2

    commit_resp = client.post(
        "/api/v1/upload/commit",
        json={
            "staged_upload_id": inspected["staged_upload_id"],
            "options": [{"item_id": inspected["items"][0]["item_id"], "date_order": "DMY"}],
        },
        headers={"X-Session-Id": session_id},
    )
    assert commit_resp.status_code == 200
    tbl = commit_resp.json()["tables"][0]
    assert tbl["row_count"] == 2
    col_names = [c["name"] for c in tbl["columns"]]
    assert "Amount_2" in col_names
    assert "column_6" in col_names

    disc_col = next(c for c in tbl["columns"] if c["name"] == "Discount")
    assert disc_col["physical_type_hint"] == "percentage"
    assert pytest.approx(tbl["preview_rows"][0]["Discount"], rel=1e-4) == 0.125
    assert pytest.approx(tbl["preview_rows"][1]["Discount"], rel=1e-4) == 0.05
    assert tbl["preview_rows"][1]["Region"] is None


def test_date_ambiguity_detection_and_resolution(
    auth_client: tuple[TestClient, str],
) -> None:
    client, session_id = auth_client
    csv_bytes = b"event_date,metric\n03/04/2024,10\n05/06/2024,20\n07/08/2024,30\n"

    inspect_resp = client.post(
        "/api/v1/upload/inspect",
        files={"files": ("ambiguous.csv", csv_bytes, "text/csv")},
        headers={"X-Session-Id": session_id},
    )
    assert inspect_resp.status_code == 200
    item = inspect_resp.json()["items"][0]
    assert len(item["date_ambiguities"]) == 1

    commit_resp = client.post(
        "/api/v1/upload/commit",
        json={
            "staged_upload_id": inspect_resp.json()["staged_upload_id"],
            "options": [{"item_id": item["item_id"], "date_order": "DMY"}],
        },
        headers={"X-Session-Id": session_id},
    )
    assert commit_resp.status_code == 200
    first_date = commit_resp.json()["tables"][0]["preview_rows"][0]["event_date"]
    assert first_date.startswith("2024-04-03")


def test_multisheet_xlsx_json_parquet_and_zip(
    auth_client: tuple[TestClient, str],
) -> None:
    client, session_id = auth_client

    wb = openpyxl.Workbook()
    ws1 = wb.active
    ws1.title = "Orders"
    ws1.append(["order_id", "amount"])
    ws1.append(["O1", 120.5])
    ws2 = wb.create_sheet("Customers")
    ws2.append(["customer_id", "city"])
    ws2.append(["C1", "Pune"])
    xlsx_buf = io.BytesIO()
    wb.save(xlsx_buf)

    json_bytes = json.dumps(
        {"records": [{"id": 1, "user": {"dept": "Engineering"}}, {"id": 2, "user": {"dept": "Sales"}}]}
    ).encode("utf-8")

    pq_buf = io.BytesIO()
    pq.write_table(pa.Table.from_pandas(pd.DataFrame({"sensor": ["A", "B"], "reading": [1.5, 2.5]})), pq_buf)

    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w") as zf:
        zf.writestr("metrics.tsv", "day\tvisits\n2024-01-01\t42\n2024-01-02\t58\n")

    inspect_resp = client.post(
        "/api/v1/upload/inspect",
        files=[
            ("files", ("workbook.xlsx", xlsx_buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
            ("files", ("nested.json", json_bytes, "application/json")),
            ("files", ("sensors.parquet", pq_buf.getvalue(), "application/octet-stream")),
            ("files", ("bundle.zip", zip_buf.getvalue(), "application/zip")),
        ],
        headers={"X-Session-Id": session_id},
    )
    assert inspect_resp.status_code == 200
    items = inspect_resp.json()["items"]
    assert items[0]["sheets"] == ["Orders", "Customers"]
    assert items[3]["archive_files"] == ["metrics.tsv"]

    commit_resp = client.post(
        "/api/v1/upload/commit",
        json={
            "staged_upload_id": inspect_resp.json()["staged_upload_id"],
            "options": [
                {
                    "item_id": items[0]["item_id"],
                    "selected_sheets": ["Orders", "Customers"],
                    "load_sheets_separately": True,
                }
            ],
        },
        headers={"X-Session-Id": session_id},
    )
    assert commit_resp.status_code == 200
    assert len(commit_resp.json()["tables"]) == 5


def test_zip_slip_rejected(auth_client: tuple[TestClient, str]) -> None:
    client, sid = auth_client
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w") as zf:
        zf.writestr("../../evil.csv", "a,b\n1,2\n")

    resp = client.post(
        "/api/v1/upload/inspect",
        files={"files": ("slip.zip", zip_buf.getvalue(), "application/zip")},
        headers={"X-Session-Id": sid},
    )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "unsafe_archive_path"


def test_zip_file_count_limit_rejected(auth_client: tuple[TestClient, str]) -> None:
    client, sid = auth_client
    # auth_client sets MAX_ZIP_FILES=5; upload 6 files inside archive
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w") as zf:
        for i in range(6):
            zf.writestr(f"part_{i}.csv", "a,b\n1,2\n")

    resp = client.post(
        "/api/v1/upload/inspect",
        files={"files": ("many.zip", zip_buf.getvalue(), "application/zip")},
        headers={"X-Session-Id": sid},
    )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "archive_too_many_files"


def test_zero_byte_empty_file_rejected(auth_client: tuple[TestClient, str]) -> None:
    client, sid = auth_client
    resp = client.post(
        "/api/v1/upload/inspect",
        files={"files": ("empty.csv", b"", "text/csv")},
        headers={"X-Session-Id": sid},
    )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "empty_file"


def test_magic_byte_mismatch_png_exe_and_bad_parquet(auth_client: tuple[TestClient, str]) -> None:
    client, sid = auth_client

    r_png = client.post(
        "/api/v1/upload/inspect",
        files={"files": ("fake.csv", b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR", "text/csv")},
        headers={"X-Session-Id": sid},
    )
    assert r_png.status_code == 400
    assert r_png.json()["error"]["code"] == "extension_mismatch"

    r_exe = client.post(
        "/api/v1/upload/inspect",
        files={"files": ("payload.csv", b"MZ\x90\x00\x03\x00\x00\x00", "text/csv")},
        headers={"X-Session-Id": sid},
    )
    assert r_exe.status_code == 400
    assert r_exe.json()["error"]["code"] == "extension_mismatch"

    r_pq = client.post(
        "/api/v1/upload/inspect",
        files={"files": ("bad.parquet", b"NOT_PARQUET_BYTES", "application/octet-stream")},
        headers={"X-Session-Id": sid},
    )
    assert r_pq.status_code == 400
    assert r_pq.json()["error"]["code"] == "invalid_magic_bytes"


def test_password_protected_and_corrupt_xlsx_rejected(auth_client: tuple[TestClient, str]) -> None:
    client, sid = auth_client

    r_enc = client.post(
        "/api/v1/upload/inspect",
        files={"files": ("locked.xlsx", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1encrypted", "application/octet-stream")},
        headers={"X-Session-Id": sid},
    )
    assert r_enc.status_code == 400
    assert r_enc.json()["error"]["code"] == "password_protected_file"

    r_corrupt = client.post(
        "/api/v1/upload/inspect",
        files={"files": ("broken.xlsx", b"PK\x03\x04corrupted_bytes", "application/octet-stream")},
        headers={"X-Session-Id": sid},
    )
    assert r_corrupt.status_code == 400
    assert r_corrupt.json()["error"]["code"] == "corrupt_file"


def test_csv_formula_injection_guard() -> None:
    assert sanitize_csv_cell("=CMD|'/C calc'!A0") == "'=CMD|'/C calc'!A0"
    assert sanitize_csv_cell("+SUM(A1:A2)") == "'+SUM(A1:A2)"
    assert sanitize_csv_cell("-2+3") == "'-2+3"
    assert sanitize_csv_cell("@SUM(1,2)") == "'@SUM(1,2)"
    assert sanitize_csv_cell("\t=1") == "'\t=1"
    assert sanitize_csv_cell("\r=1") == "'\r=1"
    assert sanitize_csv_cell(" =HYPERLINK()") == "' =HYPERLINK()"
    assert sanitize_csv_cell("Safe Text") == "Safe Text"
    assert sanitize_csv_cell(-42.5) == -42.5

    df = pd.DataFrame({"note": ["=1+1", "ok"], "value": [-10.5, 25.0]})
    safe_df = sanitize_dataframe_for_csv(df)
    assert safe_df.loc[0, "note"] == "'=1+1"
    assert safe_df.loc[1, "note"] == "ok"
    assert safe_df.loc[0, "value"] == -10.5
