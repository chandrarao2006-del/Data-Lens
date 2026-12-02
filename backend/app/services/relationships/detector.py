from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path
import re
from typing import Optional
import uuid

import duckdb
import pandas as pd

from app.core.exceptions import DataLensError
from app.models.ingestion import ChangeLogEntry, LoadedTableSummary
from app.models.relationship import (
    CardinalityType,
    JoinExecuteResponse,
    JoinPlanRequest,
    MeasureAuditEntry,
    RelationshipCandidate,
    RelationshipsInspectResponse,
    TableGrainInfo,
)
from app.models.common import AuditMetadata
from app.services.ingestion.session_store import (
    get_session_paths,
    get_table_summary,
    list_session_tables,
    save_table_to_session,
)
from app.services.profiling.profiler import profile_dataframe


def _quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _normalize_col_tokens(name: str) -> set[str]:
    clean = re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()
    return {t for t in clean.split() if t}


def _name_similarity(a: str, b: str) -> float:
    al, bl = a.lower().strip(), b.lower().strip()
    if al == bl:
        return 1.0
    tok_a = _normalize_col_tokens(al)
    tok_b = _normalize_col_tokens(bl)
    if tok_a and tok_b and (tok_a == tok_b):
        return 0.95
    if (al.endswith("_id") and bl.endswith("_id")) or (al == "id" or bl == "id"):
        return SequenceMatcher(None, al, bl).ratio()
    return SequenceMatcher(None, al, bl).ratio()


def _is_key_compatible(dtype_a: str, dtype_b: str) -> bool:
    num_tokens = ("int", "uint")
    str_tokens = ("object", "string", "str")
    a_l, b_l = dtype_a.lower(), dtype_b.lower()
    if any(t in a_l for t in num_tokens) and any(t in b_l for t in num_tokens):
        return True
    if any(t in a_l for t in str_tokens) and any(t in b_l for t in str_tokens):
        return True
    # Allow integer <-> string key fallback via VARCHAR cast if names match closely
    if (any(t in a_l for t in num_tokens) and any(t in b_l for t in str_tokens)) or (
        any(t in b_l for t in num_tokens) and any(t in a_l for t in str_tokens)
    ):
        return True
    return False


NON_KEY_NAME_TOKENS = {
    "amount",
    "total",
    "price",
    "value",
    "revenue",
    "cost",
    "profit",
    "salary",
    "discount",
    "score",
    "rating",
    "quantity",
    "qty",
    "freight",
}


def _looks_like_measure_column(col_name: str, physical_hint: Optional[str]) -> bool:
    if physical_hint in {"currency", "percentage", "datetime", "boolean"}:
        return True
    tokens = _normalize_col_tokens(col_name)
    if tokens & {"id", "key", "code", "uuid"}:
        return False
    return bool(tokens & NON_KEY_NAME_TOKENS)


def _detect_table_grain(conn: duckdb.DuckDBPyConnection, pq_path: Path, summary: LoadedTableSummary) -> TableGrainInfo:
    """Use exact DuckDB distinctness checks to identify each table's grain."""
    if summary.row_count == 0:
        return TableGrainInfo(
            table_id=summary.table_id,
            display_name=summary.display_name,
            row_count=0,
            grain_description="Empty table (0 rows)",
        )

    unique_keys: list[str] = []
    best_key: Optional[str] = None
    best_ratio = 0.0

    path_lit = pq_path.as_posix().replace("'", "''")
    for col in summary.columns:
        if "float" in col.dtype.lower() or "datetime" in col.dtype.lower():
            continue
        if _looks_like_measure_column(col.name, col.physical_type_hint):
            continue
        qcol = _quote_ident(col.name)
        row = conn.execute(
            f"SELECT COUNT({qcol}) AS non_null, COUNT(DISTINCT {qcol}) AS uniq FROM read_parquet('{path_lit}')"
        ).fetchone()
        if row is None:
            continue
        non_null, uniq = int(row[0]), int(row[1])
        if non_null == summary.row_count and uniq == summary.row_count:
            unique_keys.append(col.name)
        ratio = uniq / max(summary.row_count, 1)
        if ratio > best_ratio and ("id" in col.name.lower() or "key" in col.name.lower() or "code" in col.name.lower()):
            best_ratio = ratio
            best_key = col.name

    if unique_keys:
        grain_desc = f"1 row per {unique_keys[0]}"
    elif best_key:
        grain_desc = f"Multi-row detail grain (repeats '{best_key}', {best_ratio * 100:.0f}% unique)"
    else:
        grain_desc = f"Tabular grain ({summary.row_count:,} rows, no single unique key column)"

    return TableGrainInfo(
        table_id=summary.table_id,
        display_name=summary.display_name,
        row_count=summary.row_count,
        unique_key_candidates=unique_keys,
        grain_description=grain_desc,
    )


def _exact_duckdb_key_check(
    conn: duckdb.DuckDBPyConnection,
    left_path: Path,
    left_key: str,
    right_path: Path,
    right_key: str,
) -> tuple[int, int, int, int, int]:
    """Run an exact DuckDB query over full Parquet files to confirm overlap & cardinality."""
    lp = left_path.as_posix().replace("'", "''")
    rp = right_path.as_posix().replace("'", "''")
    lk = _quote_ident(left_key)
    rk = _quote_ident(right_key)

    l_stats = conn.execute(
        f"""
        SELECT
            COUNT(NULLIF(TRIM(CAST({lk} AS VARCHAR)), '')) AS nn,
            COUNT(DISTINCT NULLIF(TRIM(CAST({lk} AS VARCHAR)), '')) AS uniq
        FROM read_parquet('{lp}')
        """
    ).fetchone()
    r_stats = conn.execute(
        f"""
        SELECT
            COUNT(NULLIF(TRIM(CAST({rk} AS VARCHAR)), '')) AS nn,
            COUNT(DISTINCT NULLIF(TRIM(CAST({rk} AS VARCHAR)), '')) AS uniq
        FROM read_parquet('{rp}')
        """
    ).fetchone()

    overlap_row = conn.execute(
        f"""
        WITH l_keys AS (
            SELECT DISTINCT NULLIF(TRIM(CAST({lk} AS VARCHAR)), '') AS k
            FROM read_parquet('{lp}')
            WHERE NULLIF(TRIM(CAST({lk} AS VARCHAR)), '') IS NOT NULL
        ),
        r_keys AS (
            SELECT DISTINCT NULLIF(TRIM(CAST({rk} AS VARCHAR)), '') AS k
            FROM read_parquet('{rp}')
            WHERE NULLIF(TRIM(CAST({rk} AS VARCHAR)), '') IS NOT NULL
        )
        SELECT COUNT(*) FROM l_keys INNER JOIN r_keys ON l_keys.k = r_keys.k
        """
    ).fetchone()

    l_nn = int(l_stats[0]) if l_stats else 0
    l_uniq = int(l_stats[1]) if l_stats else 0
    r_nn = int(r_stats[0]) if r_stats else 0
    r_uniq = int(r_stats[1]) if r_stats else 0
    overlap = int(overlap_row[0]) if overlap_row else 0
    return l_nn, l_uniq, r_nn, r_uniq, overlap


def _classify_cardinality(l_nn: int, l_uniq: int, r_nn: int, r_uniq: int) -> CardinalityType:
    l_one = l_nn > 0 and l_uniq == l_nn
    r_one = r_nn > 0 and r_uniq == r_nn
    if l_one and r_one:
        return "1:1"
    if l_one and not r_one:
        return "1:N"
    if not l_one and r_one:
        return "N:1"
    return "N:M"


def detect_session_relationships(session_id: str) -> RelationshipsInspectResponse:
    """Inspect all tables in the session and confirm candidate relationships via exact DuckDB queries."""
    tables = list_session_tables(session_id)
    paths = get_session_paths(session_id)

    conn = duckdb.connect(database=":memory:")
    try:
        grains: list[TableGrainInfo] = []
        for tbl in tables:
            pq_path = paths["processed"] / f"{tbl.table_id}.parquet"
            grains.append(_detect_table_grain(conn, pq_path, tbl))

        candidates: list[RelationshipCandidate] = []
        for i in range(len(tables)):
            for j in range(i + 1, len(tables)):
                left_tbl = tables[i]
                right_tbl = tables[j]
                if left_tbl.table_id == right_tbl.table_id:
                    continue
                left_pq = paths["processed"] / f"{left_tbl.table_id}.parquet"
                right_pq = paths["processed"] / f"{right_tbl.table_id}.parquet"

                for lcol in left_tbl.columns:
                    if "float" in lcol.dtype.lower() or "datetime" in lcol.dtype.lower():
                        continue
                    if _looks_like_measure_column(lcol.name, lcol.physical_type_hint):
                        continue
                    for rcol in right_tbl.columns:
                        if "float" in rcol.dtype.lower() or "datetime" in rcol.dtype.lower():
                            continue
                        if _looks_like_measure_column(rcol.name, rcol.physical_type_hint):
                            continue
                        if not _is_key_compatible(lcol.dtype, rcol.dtype):
                            continue

                        name_sim = _name_similarity(lcol.name, rcol.name)
                        if name_sim < 0.65:
                            continue

                        l_nn, l_uniq, r_nn, r_uniq, overlap = _exact_duckdb_key_check(
                            conn, left_pq, lcol.name, right_pq, rcol.name
                        )
                        if overlap == 0 or l_uniq == 0 or r_uniq == 0:
                            continue

                        overlap_ratio = overlap / max(min(l_uniq, r_uniq), 1)
                        if overlap_ratio < 0.15 and name_sim < 0.95:
                            continue

                        cardinality = _classify_cardinality(l_nn, l_uniq, r_nn, r_uniq)
                        # Orient 1:N cleanly when possible
                        if cardinality == "N:1":
                            l_tbl, r_tbl = right_tbl, left_tbl
                            lk_name, rk_name = rcol.name, lcol.name
                            l_distinct, r_distinct = r_uniq, l_uniq
                            cardinality = "1:N"
                        else:
                            l_tbl, r_tbl = left_tbl, right_tbl
                            lk_name, rk_name = lcol.name, rcol.name
                            l_distinct, r_distinct = l_uniq, r_uniq

                        rec_pre_agg = cardinality in {"1:N", "N:M"}
                        reason = (
                            f"Right table '{r_tbl.display_name}' has multiple rows per '{rk_name}' ({cardinality}); "
                            "pre-aggregating before joining prevents measure inflation."
                            if rec_pre_agg
                            else f"Key uniqueness confirmed by exact DuckDB check ({cardinality})."
                        )
                        confidence = round(min(0.99, 0.45 * name_sim + 0.55 * overlap_ratio), 2)

                        candidates.append(
                            RelationshipCandidate(
                                relationship_id=f"rel_{uuid.uuid4().hex[:8]}",
                                left_table_id=l_tbl.table_id,
                                left_table_name=l_tbl.display_name,
                                left_key=lk_name,
                                right_table_id=r_tbl.table_id,
                                right_table_name=r_tbl.display_name,
                                right_key=rk_name,
                                cardinality=cardinality,
                                left_distinct_keys=l_distinct,
                                right_distinct_keys=r_distinct,
                                exact_overlap_keys=overlap,
                                overlap_ratio=round(overlap_ratio, 4),
                                confidence=confidence,
                                recommended_pre_aggregate=rec_pre_agg,
                                pre_aggregate_reason=reason,
                            )
                        )
    finally:
        conn.close()

    candidates.sort(key=lambda c: c.confidence, reverse=True)
    return RelationshipsInspectResponse(
        tables=grains,
        relationships=candidates,
        meta=AuditMetadata(
            session_id=session_id,
            rows_used=sum(t.row_count for t in tables),
            total_rows=sum(t.row_count for t in tables),
            columns_used=[c.name for t in tables for c in t.columns],
            calculation_description=(
                "Inspected table grains and confirmed candidate join keys with exact DuckDB distinctness and overlap queries."
            ),
            is_demo_data=any(t.is_demo_data for t in tables),
        ),
    )


def _pre_aggregate_right_table(
    right_df: pd.DataFrame,
    right_key: str,
    right_summary: LoadedTableSummary,
) -> pd.DataFrame:
    """Aggregate the 'many' side to the join key grain before joining so measures are never duplicated."""
    profiles = profile_dataframe(right_df, right_summary)
    role_map = {p.name: (p.physical_type, p.semantic_role) for p in profiles}

    work = right_df.copy()
    work["__join_key"] = work[right_key].astype(str).str.strip()
    work = work[work["__join_key"].notna() & (work["__join_key"] != "") & (work["__join_key"] != "None")]

    agg_dict: dict[str, str] = {}
    for col in work.columns:
        if col in {right_key, "__join_key"}:
            continue
        ptype, role = role_map.get(str(col), ("text", "text_note"))
        if pd.api.types.is_numeric_dtype(work[col]) and not pd.api.types.is_bool_dtype(work[col]):
            if role == "rating" or ptype == "percentage" or role == "discount":
                agg_dict[str(col)] = "mean"
            else:
                agg_dict[str(col)] = "sum"
        else:
            agg_dict[str(col)] = "first"

    grouped = work.groupby("__join_key", as_index=False)
    if agg_dict:
        agg_df = grouped.agg(agg_dict)
    else:
        agg_df = grouped.size()[["__join_key"]]

    counts = grouped.size().rename(columns={"size": f"{right_summary.display_name}_record_count"})
    merged = agg_df.merge(counts, on="__join_key", how="left")
    merged = merged.rename(columns={"__join_key": right_key})
    return merged


def execute_safe_join(session_id: str, plan: JoinPlanRequest) -> JoinExecuteResponse:
    """Execute user-confirmed join plan with optional many-side pre-aggregation and exact measure conservation audit."""
    if plan.left_table_id == plan.right_table_id:
        raise DataLensError("Select two different tables to join.", status_code=400, code="self_join_not_supported")

    left_summary = get_table_summary(session_id, plan.left_table_id)
    right_summary = get_table_summary(session_id, plan.right_table_id)
    paths = get_session_paths(session_id)

    left_pq = paths["processed"] / f"{left_summary.table_id}.parquet"
    right_pq = paths["processed"] / f"{right_summary.table_id}.parquet"

    left_df = pd.read_parquet(left_pq)
    right_df = pd.read_parquet(right_pq)

    if plan.left_key not in left_df.columns or plan.right_key not in right_df.columns:
        raise DataLensError("Selected join key column was not found.", status_code=400, code="column_not_found")

    conn = duckdb.connect(database=":memory:")
    try:
        l_nn, l_uniq, r_nn, r_uniq, overlap = _exact_duckdb_key_check(
            conn, left_pq, plan.left_key, right_pq, plan.right_key
        )
    finally:
        conn.close()

    if overlap == 0:
        raise DataLensError(
            f"No overlapping non-null key values found between '{plan.left_key}' and '{plan.right_key}'.",
            status_code=400,
            code="zero_key_overlap",
        )

    cardinality = _classify_cardinality(l_nn, l_uniq, r_nn, r_uniq)
    warnings: list[str] = []

    # Record exact source sums BEFORE joining for all left numeric columns
    left_numeric_cols = [
        str(c)
        for c in left_df.columns
        if c != plan.left_key and pd.api.types.is_numeric_dtype(left_df[c]) and not pd.api.types.is_bool_dtype(left_df[c])
    ]
    before_sums: dict[str, float] = {
        c: float(left_df[c].fillna(0).sum()) for c in left_numeric_cols
    }

    pre_aggregated = False
    right_for_join = right_df.copy()
    if plan.pre_aggregate_many and cardinality in {"1:N", "N:M"}:
        right_for_join = _pre_aggregate_right_table(right_df, plan.right_key, right_summary)
        pre_aggregated = True
    elif not plan.pre_aggregate_many and cardinality in {"1:N", "N:M"}:
        warnings.append(
            f"Pre-aggregation was disabled for a {cardinality} join; left-table rows and numeric measures may multiply."
        )

    # Disambiguate colliding right-side column names
    right_slug = re.sub(r"[^A-Za-z0-9_]+", "_", right_summary.display_name).strip("_") or "right"
    rename_map: dict[str, str] = {}
    for col in right_for_join.columns:
        if col == plan.right_key:
            continue
        if col in left_df.columns:
            rename_map[str(col)] = f"{right_slug}__{col}"
    if rename_map:
        right_for_join = right_for_join.rename(columns=rename_map)

    left_work = left_df.copy()
    left_work["__join_k"] = left_work[plan.left_key].astype(str).str.strip()
    right_for_join["__join_k"] = right_for_join[plan.right_key].astype(str).str.strip()
    right_cols_to_merge = [c for c in right_for_join.columns if c != plan.right_key]

    joined_df = left_work.merge(
        right_for_join[right_cols_to_merge],
        on="__join_k",
        how=plan.join_type,
    ).drop(columns=["__join_k"])

    # Measure conservation audit
    measure_audit: list[MeasureAuditEntry] = []
    audit_passed = True
    for col in left_numeric_cols:
        sum_before = before_sums[col]
        sum_after = float(joined_df[col].fillna(0).sum()) if col in joined_df.columns else 0.0
        diff = round(sum_after - sum_before, 6)
        tol = max(1e-4, abs(sum_before) * 1e-6)
        conserved = abs(diff) <= tol
        if not conserved:
            audit_passed = False
        measure_audit.append(
            MeasureAuditEntry(
                column=col,
                source_table=left_summary.display_name,
                sum_before=round(sum_before, 4),
                sum_after=round(sum_after, 4),
                difference=diff,
                conserved=conserved,
            )
        )

    if not audit_passed:
        warnings.append(
            "Measure conservation check detected a total mismatch after joining. Enable pre-aggregation for 1:N joins."
        )

    hint_map = {c.name: c.physical_type_hint for c in left_summary.columns if c.physical_type_hint}
    for col_info in right_summary.columns:
        mapped_name = rename_map.get(col_info.name, col_info.name)
        if col_info.physical_type_hint and mapped_name not in hint_map:
            hint_map[mapped_name] = col_info.physical_type_hint

    out_name = (
        plan.output_table_name.strip()
        if plan.output_table_name and plan.output_table_name.strip()
        else f"{left_summary.display_name} + {right_summary.display_name}"
    )

    join_log = ChangeLogEntry(
        entry_id=uuid.uuid4().hex[:10],
        timestamp=datetime.now(timezone.utc).isoformat(),
        action="relational_join",
        description=(
            f"Joined '{left_summary.display_name}' ({plan.left_key}) with '{right_summary.display_name}' "
            f"({plan.right_key}) [{plan.join_type.upper()}, {cardinality}"
            f"{', pre-aggregated right side' if pre_aggregated else ''}]."
        ),
        reversible=False,
        snapshot_version=0,
    )

    joined_summary = save_table_to_session(
        session_id=session_id,
        df=joined_df,
        raw_df=None,
        display_name=out_name,
        source_filename=f"joined:{left_summary.display_name}+{right_summary.display_name}",
        source_format="joined",
        physical_hints=hint_map,
        changelog=[join_log],
        warnings=warnings,
        is_demo_data=left_summary.is_demo_data or right_summary.is_demo_data,
    )

    return JoinExecuteResponse(
        joined_table=joined_summary,
        cardinality_detected=cardinality,
        pre_aggregated_right=pre_aggregated,
        measure_audit=measure_audit,
        audit_passed=audit_passed,
        warnings=warnings,
        meta=AuditMetadata(
            session_id=session_id,
            table_id=joined_summary.table_id,
            rows_used=joined_summary.row_count,
            total_rows=joined_summary.row_count,
            columns_used=[c.name for c in joined_summary.columns],
            calculation_description=(
                f"Confirmed {cardinality} join on {plan.left_key}={plan.right_key} "
                f"({'pre-aggregated right table' if pre_aggregated else 'direct join'}); "
                f"verified {len(measure_audit)} numeric measure sum(s)."
            ),
            is_demo_data=joined_summary.is_demo_data,
        ),
    )
