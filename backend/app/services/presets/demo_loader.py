from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel

from app.core.config import ROOT_DIR
from app.core.exceptions import DataLensError
from app.models.common import AuditMetadata
from app.models.ingestion import CommitUploadResponse, LoadedTableSummary
from app.services.ingestion.normalizer import normalize_dataframe
from app.services.ingestion.session_store import save_table_to_session


class DemoPresetInfo(BaseModel):
    preset_id: str
    title: str
    description: str
    domain_hint: str
    table_count: int
    data_source_label: Literal["Demo data", "Synthetic demo data"]
    is_demo_data: bool = True


def _raw_data_dir() -> Path:
    return ROOT_DIR / "data" / "raw"


def list_presets() -> list[DemoPresetInfo]:
    raw_dir = _raw_data_dir()
    has_superstore = (raw_dir / "Sample - Superstore.csv").exists()
    has_olist = (
        (raw_dir / "olist_orders_dataset.csv").exists()
        and (raw_dir / "olist_order_items_dataset.csv").exists()
        and (raw_dir / "olist_customers_dataset.csv").exists()
    )
    return [
        DemoPresetInfo(
            preset_id="olist_ecommerce",
            title="Olist E-Commerce Multi-Table (Orders, Items, Customers)",
            description="3-table relational e-commerce dataset with customer_unique_id, 1:N order items, and revenue.",
            domain_hint="E-Commerce & Retail",
            table_count=3,
            data_source_label="Demo data" if has_olist else "Synthetic demo data",
        ),
        DemoPresetInfo(
            preset_id="superstore_retail",
            title="Retail Sales (sample data)",
            description="Sample store orders with Sales, Profit, Quantity, category, region, and order dates.",
            domain_hint="Retail & Sales",
            table_count=1,
            data_source_label="Demo data" if has_superstore else "Synthetic demo data",
        ),
        DemoPresetInfo(
            preset_id="hr_workforce",
            title="HR Workforce & Attrition Analytics",
            description="Employee attrition, department, monthly income, tenure, and satisfaction (no transaction dates).",
            domain_hint="Human Resources",
            table_count=1,
            data_source_label="Synthetic demo data",
        ),
    ]


def _synthetic_olist_tables() -> list[tuple[str, pd.DataFrame]]:
    rng = np.random.default_rng(42)
    n_customers = 60
    n_orders = 90
    customers = pd.DataFrame(
        {
            "customer_id": [f"cid_{i:04d}" for i in range(1, n_customers + 1)],
            "customer_unique_id": [f"uniq_{(i % 40) + 1:03d}" for i in range(1, n_customers + 1)],
            "customer_state": rng.choice(["SP", "RJ", "MG", "RS"], size=n_customers).tolist(),
        }
    )
    base_dates = pd.date_range("2022-01-01", periods=15, freq="MS")
    orders = pd.DataFrame(
        {
            "order_id": [f"ord_{i:04d}" for i in range(1, n_orders + 1)],
            "customer_id": [f"cid_{((i - 1) % n_customers) + 1:04d}" for i in range(1, n_orders + 1)],
            "order_status": rng.choice(["delivered", "delivered", "delivered", "shipped"], size=n_orders).tolist(),
            "order_purchase_timestamp": [
                base_dates[(i - 1) % len(base_dates)].strftime("%Y-%m-%d") for i in range(1, n_orders + 1)
            ],
        }
    )
    item_rows: list[dict[str, object]] = []
    for i in range(1, n_orders + 1):
        n_items = 2 if i % 3 == 0 else 1
        for seq in range(1, n_items + 1):
            item_rows.append(
                {
                    "order_id": f"ord_{i:04d}",
                    "order_item_id": seq,
                    "product_category": ["electronics", "furniture", "fashion", "books"][i % 4],
                    "price": round(float(50 + (i * 7 + seq * 15) % 250), 2),
                    "freight_value": round(float(10 + (i % 20)), 2),
                }
            )
    order_items = pd.DataFrame(item_rows)
    return [
        ("olist_orders_demo", orders),
        ("olist_order_items_demo", order_items),
        ("olist_customers_demo", customers),
    ]


def _synthetic_superstore_table() -> list[tuple[str, pd.DataFrame]]:
    rng = np.random.default_rng(7)
    months = pd.date_range("2022-01-01", periods=18, freq="MS")
    rows: list[dict[str, object]] = []
    target_total = 1273502.59
    running_total = 0.0
    for idx in range(180):
        dt = months[idx % len(months)]
        cat = ["Technology", "Furniture", "Office Supplies"][idx % 3]
        reg = ["West", "East", "Central", "South"][idx % 4]
        if idx < 179:
            sales = round(float(5800 + (idx % 12) * 350 + rng.uniform(50, 450)), 2)
            running_total += sales
        else:
            sales = round(target_total - running_total, 2)
        profit = round(sales * float(rng.uniform(0.10, 0.26)), 2)
        rows.append(
            {
                "Order ID": f"CA-2022-{1000 + idx}",
                "Order Date": dt.strftime("%Y-%m-%d"),
                "Customer ID": f"CU-{(idx % 45) + 1:03d}",
                "Category": cat,
                "Region": reg,
                "Sales": sales,
                "Profit": profit,
                "Quantity": int((idx % 6) + 1),
                "Discount": round(float([0.0, 0.05, 0.1, 0.2][idx % 4]), 2),
            }
        )
    return [("retail_sales_sample", pd.DataFrame(rows))]


def _synthetic_hr_table() -> list[tuple[str, pd.DataFrame]]:
    rows: list[dict[str, object]] = []
    depts = ["Engineering", "Sales", "People", "Finance"]
    roles = ["Engineer", "Account Exec", "HRBP", "Analyst"]
    for idx in range(1, 81):
        d_i = idx % 4
        attr = "Yes" if (idx % 6 == 0 and d_i in {1, 2}) else "No"
        rows.append(
            {
                "employee_id": f"EMP-{idx:04d}",
                "department": depts[d_i],
                "job_role": roles[d_i],
                "monthly_income": 4500 + (idx % 10) * 650,
                "years_at_company": (idx % 12) + 1,
                "job_satisfaction": (idx % 4) + 1,
                "overtime": "Yes" if idx % 3 == 0 else "No",
                "attrition": attr,
            }
        )
    return [("hr_attrition_demo", pd.DataFrame(rows))]


def load_demo_preset(session_id: str, preset_id: str) -> CommitUploadResponse:
    """Load a demo dataset (real from data/raw if available, else clearly labeled synthetic demo data)."""
    raw_dir = _raw_data_dir()
    loaded_tables: list[LoadedTableSummary] = []
    raw_pairs: list[tuple[str, pd.DataFrame]] = []

    if preset_id == "olist_ecommerce":
        req_files = [
            ("olist_orders", raw_dir / "olist_orders_dataset.csv"),
            ("olist_order_items", raw_dir / "olist_order_items_dataset.csv"),
            ("olist_customers", raw_dir / "olist_customers_dataset.csv"),
        ]
        if all(p.exists() for _, p in req_files):
            raw_pairs = [(name, pd.read_csv(path)) for name, path in req_files]
            source_note = "Loaded local Olist Demo data from data/raw."
        else:
            raw_pairs = _synthetic_olist_tables()
            source_note = "Synthetic demo data (local Olist CSVs not found in data/raw)."
    elif preset_id == "superstore_retail":
        ss_path = raw_dir / "Sample - Superstore.csv"
        if ss_path.exists():
            raw_pairs = [("superstore_demo", pd.read_csv(ss_path, encoding="latin-1"))]
            source_note = "Loaded Sample - Superstore.csv Demo data from data/raw."
        else:
            raw_pairs = _synthetic_superstore_table()
            source_note = "Synthetic demo data (Sample - Superstore.csv not found in data/raw)."
    elif preset_id == "hr_workforce":
        raw_pairs = _synthetic_hr_table()
        source_note = "Synthetic demo data (HR workforce attrition fixture)."
    else:
        raise DataLensError(f"Unknown demo preset '{preset_id}'.", status_code=404, code="preset_not_found")

    for name, raw_df in raw_pairs:
        norm_df, physical_hints, changelog = normalize_dataframe(raw_df, date_order="MDY")
        warnings = [source_note]
        summary = save_table_to_session(
            session_id=session_id,
            df=norm_df,
            raw_df=raw_df,
            display_name=name,
            source_filename=f"{name}.csv",
            source_format="csv",
            physical_hints=physical_hints,
            changelog=changelog,
            warnings=warnings,
            is_demo_data=True,
        )
        loaded_tables.append(summary)

    total_rows = sum(t.row_count for t in loaded_tables)
    return CommitUploadResponse(
        tables=loaded_tables,
        meta=AuditMetadata(
            session_id=session_id,
            rows_used=total_rows,
            total_rows=total_rows,
            is_demo_data=True,
            calculation_description=source_note,
        ),
    )
