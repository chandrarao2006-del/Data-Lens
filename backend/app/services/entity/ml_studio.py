from typing import Optional

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.compose import ColumnTransformer
from sklearn.decomposition import PCA
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import accuracy_score, f1_score, mean_absolute_error, r2_score, silhouette_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from app.core.exceptions import DataLensError
from app.models.analytics import GlobalFilterSpec
from app.models.common import AuditMetadata
from app.models.entity import (
    ClusterPoint,
    ClusterProfile,
    ClusterResponse,
    FeatureImportanceItem,
    SupervisedResponse,
)
from app.services.analytics.domain_kpis import _pick_numeric_measures
from app.services.analytics.query_engine import get_parquet_path
from app.services.forecasting.forecaster import _apply_global_filters_df
from app.services.profiling.service import build_table_profile


def run_clustering(
    session_id: str,
    table_id: str,
    feature_columns: Optional[list[str]],
    n_clusters: Optional[int],
    filters: GlobalFilterSpec,
) -> ClusterResponse:
    """Silhouette-selected K-Means clustering + 2D PCA visualization on scaled numeric features."""
    profile = build_table_profile(session_id, table_id)
    pq_path = get_parquet_path(session_id, table_id)
    df = pd.read_parquet(pq_path)

    measures = _pick_numeric_measures(profile.columns)
    measure_names = [m.name for m in measures]
    if feature_columns:
        unknown = [c for c in feature_columns if c not in {col.name for col in profile.columns}]
        if unknown:
            raise DataLensError(
                f"Unknown cluster feature column(s): {', '.join(unknown)}",
                status_code=400,
                code="invalid_cluster_column",
            )
        selected_feats = feature_columns
    else:
        selected_feats = measure_names[:6]

    if len(selected_feats) < 2:
        return ClusterResponse(
            available=False,
            unavailable_reason="Requires: at least 2 numeric measure columns for K-Means + PCA clustering.",
            required_roles=["2+ numeric measures"],
            meta=AuditMetadata(
                session_id=session_id,
                table_id=table_id,
                rows_used=0,
                total_rows=profile.row_count,
                is_demo_data=profile.is_demo_data,
                calculation_description="Clustering unavailable: fewer than 2 numeric measures.",
            ),
        )

    filtered_df, applied_desc, filter_cols = _apply_global_filters_df(df, filters, None)
    num_df = filtered_df[selected_feats].apply(pd.to_numeric, errors="coerce")
    num_df = num_df.dropna(how="all")
    if len(num_df) < 10:
        return ClusterResponse(
            available=False,
            unavailable_reason=f"Requires: at least 10 valid rows for clustering (found {len(num_df)}).",
            features_used=selected_feats,
            meta=AuditMetadata(
                session_id=session_id,
                table_id=table_id,
                rows_used=len(num_df),
                total_rows=profile.row_count,
                filters_applied=applied_desc,
                columns_used=list(dict.fromkeys([*selected_feats, *filter_cols])),
                is_demo_data=profile.is_demo_data,
                calculation_description="Clustering unavailable: fewer than 10 valid observations.",
            ),
        )

    # Cap training rows at 10k deterministic sample for snappy UI/API latency while preserving structure
    if len(num_df) > 10_000:
        num_df = num_df.sample(n=10_000, random_state=42)

    imputer = SimpleImputer(strategy="median")
    x_imputed = imputer.fit_transform(num_df.to_numpy(dtype=float))
    scaler = StandardScaler()
    x_scaled = scaler.fit_transform(x_imputed)

    max_k = min(6, len(x_scaled) - 1)
    if n_clusters is not None:
        chosen_k = max(2, min(n_clusters, max_k))
        km = KMeans(n_clusters=chosen_k, random_state=42, n_init=10)
        labels = km.fit_predict(x_scaled)
        best_sil = float(silhouette_score(x_scaled, labels)) if len(set(labels)) > 1 else 0.0
    else:
        chosen_k = 2
        best_sil = -1.0
        labels = np.zeros(len(x_scaled), dtype=int)
        for cand_k in range(2, max_k + 1):
            km = KMeans(n_clusters=cand_k, random_state=42, n_init=10)
            cand_labels = km.fit_predict(x_scaled)
            if len(set(cand_labels)) < 2:
                continue
            sil = float(silhouette_score(x_scaled, cand_labels))
            if sil > best_sil:
                best_sil = sil
                chosen_k = cand_k
                labels = cand_labels

    # Cluster centroid summary in original unscaled units
    prof_df = pd.DataFrame(x_imputed, columns=selected_feats)
    prof_df["_cluster"] = labels
    profiles: list[ClusterProfile] = []
    total_pts = len(prof_df)
    for cid, grp in prof_df.groupby("_cluster"):
        centroid = {feat: round(float(grp[feat].mean()), 3) for feat in selected_feats}
        sz = int(len(grp))
        profiles.append(
            ClusterProfile(
                cluster_id=int(cid),
                size=sz,
                share_pct=round((sz / total_pts) * 100.0, 2),
                centroid_means=centroid,
            )
        )

    # 2D PCA projection
    pca = PCA(n_components=2, random_state=42)
    coords = pca.fit_transform(x_scaled)
    exp_var = [round(float(v), 4) for v in pca.explained_variance_ratio_]

    # Pick a display label column if available
    cat_cols = [c.name for c in profile.columns if c.semantic_role in {"entity_id", "category", "dimension"}]
    label_series = (
        filtered_df.loc[num_df.index, cat_cols[0]].astype(str).tolist()
        if cat_cols
        else [f"Row {i + 1}" for i in range(len(num_df))]
    )

    sample_idx = list(range(len(coords)))
    if len(sample_idx) > 400:
        rng = np.random.default_rng(42)
        sample_idx = sorted(rng.choice(sample_idx, size=400, replace=False).tolist())

    points = [
        ClusterPoint(
            pc1=round(float(coords[i, 0]), 4),
            pc2=round(float(coords[i, 1]), 4),
            cluster_id=int(labels[i]),
            label=label_series[i],
        )
        for i in sample_idx
    ]

    return ClusterResponse(
        available=True,
        features_used=selected_feats,
        chosen_k=chosen_k,
        silhouette_score=round(float(best_sil), 4),
        pca_explained_variance=exp_var,
        profiles=profiles,
        points=points,
        meta=AuditMetadata(
            session_id=session_id,
            table_id=table_id,
            rows_used=total_pts,
            total_rows=profile.row_count,
            filters_applied=applied_desc,
            columns_used=list(dict.fromkeys([*selected_feats, *filter_cols])),
            is_demo_data=profile.is_demo_data,
            calculation_description=(
                f"Standardized {len(selected_feats)} numeric features, selected k={chosen_k} via silhouette score "
                f"({best_sil:.3f}), and projected 2D PCA coordinates."
            ),
        ),
    )


def run_supervised_baseline(
    session_id: str,
    table_id: str,
    target_column: str,
    feature_columns: Optional[list[str]],
    test_size: float,
    filters: GlobalFilterSpec,
) -> SupervisedResponse:
    """Opt-in supervised baseline with strict pre-fit train/test split and leakage checks."""
    profile = build_table_profile(session_id, table_id)
    pq_path = get_parquet_path(session_id, table_id)
    df = pd.read_parquet(pq_path)
    cols_by_name = {c.name: c for c in profile.columns}

    target_prof = cols_by_name.get(target_column)
    if target_prof is None:
        raise DataLensError(f"Target column '{target_column}' not found.", status_code=400, code="invalid_target_column")

    filtered_df, applied_desc, filter_cols = _apply_global_filters_df(df, filters, None)
    work = filtered_df.dropna(subset=[target_column]).copy()

    if len(work) < 20:
        return SupervisedResponse(
            available=False,
            unavailable_reason=f"Requires: at least 20 valid non-null target rows (found {len(work)}).",
            target_column=target_column,
            meta=AuditMetadata(
                session_id=session_id,
                table_id=table_id,
                rows_used=len(work),
                total_rows=profile.row_count,
                filters_applied=applied_desc,
                columns_used=[target_column, *filter_cols],
                is_demo_data=profile.is_demo_data,
                calculation_description="Supervised modeling refused due to insufficient labeled rows.",
            ),
        )

    if len(work) > 15_000:
        work = work.sample(n=15_000, random_state=42)

    leakage_warnings: list[str] = []
    if feature_columns:
        unknown = [c for c in feature_columns if c not in cols_by_name]
        if unknown:
            raise DataLensError(f"Unknown feature column(s): {', '.join(unknown)}", status_code=400, code="invalid_feature")
        candidate_cols = [c for c in feature_columns if c != target_column]
    else:
        candidate_cols = []
        for c in profile.columns:
            if c.name == target_column or c.physical_type in {"empty", "datetime"}:
                continue
            if c.semantic_role in {"entity_id", "transaction_id"} or c.is_high_cardinality:
                leakage_warnings.append(
                    f"Excluded '{c.name}' ({c.semantic_role}) by default because identifier/high-cardinality columns cause target leakage."
                )
                continue
            candidate_cols.append(c.name)

    if not candidate_cols:
        return SupervisedResponse(
            available=False,
            unavailable_reason="No eligible predictor feature columns remained after excluding target and ID columns.",
            target_column=target_column,
            leakage_warnings=leakage_warnings,
            meta=AuditMetadata(
                session_id=session_id,
                table_id=table_id,
                rows_used=len(work),
                total_rows=profile.row_count,
                is_demo_data=profile.is_demo_data,
                calculation_description="No valid feature columns available for supervised modeling.",
            ),
        )

    for cname in candidate_cols:
        cp = cols_by_name[cname]
        if cp.semantic_role in {"entity_id", "transaction_id"}:
            leakage_warnings.append(
                f"Potential leakage: feature '{cname}' has role '{cp.semantic_role}' and may memorize rows instead of generalizing."
            )

    y_raw = work[target_column]
    is_classification = (
        target_prof.physical_type in {"category", "boolean", "text"}
        or target_prof.unique_count <= 10
    )

    x_df = work[candidate_cols].copy()
    num_feats = [c for c in candidate_cols if cols_by_name[c].physical_type in {"integer", "float", "currency", "percentage", "boolean"}]
    cat_feats = [c for c in candidate_cols if c not in num_feats]

    transformers = []
    if num_feats:
        for nf in num_feats:
            x_df[nf] = pd.to_numeric(x_df[nf], errors="coerce")
        transformers.append(
            ("num", Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())]), num_feats)
        )
    if cat_feats:
        for cf in cat_feats:
            x_df[cf] = x_df[cf].astype(str)
        transformers.append(
            (
                "cat",
                Pipeline([("imp", SimpleImputer(strategy="most_frequent")), ("ohe", OneHotEncoder(handle_unknown="ignore", max_categories=20))]),
                cat_feats,
            )
        )

    preprocessor = ColumnTransformer(transformers=transformers, remainder="drop")

    if is_classification:
        y_vals = y_raw.astype(str)
        if y_vals.nunique() < 2:
            return SupervisedResponse(
                available=False,
                unavailable_reason="Classification target requires at least 2 distinct classes.",
                target_column=target_column,
                meta=AuditMetadata(
                    session_id=session_id,
                    table_id=table_id,
                    rows_used=len(work),
                    total_rows=profile.row_count,
                    is_demo_data=profile.is_demo_data,
                    calculation_description="Target column has fewer than 2 classes.",
                ),
            )
        strat = y_vals if y_vals.value_counts().min() >= 2 else None
        x_tr, x_te, y_tr, y_te = train_test_split(x_df, y_vals, test_size=test_size, random_state=42, stratify=strat)
        clf = RandomForestClassifier(n_estimators=60, max_depth=8, random_state=42) if len(x_tr) >= 40 else LogisticRegression(max_iter=500)
        pipe = Pipeline([("prep", preprocessor), ("model", clf)])
        pipe.fit(x_tr, y_tr)
        preds = pipe.predict(x_te)
        acc = float(accuracy_score(y_te, preds))
        f1 = float(f1_score(y_te, preds, average="weighted", zero_division=0))
        metrics = {"accuracy": round(acc, 4), "weighted_f1": round(f1, 4)}
        if acc >= 0.99:
            leakage_warnings.append(
                f"Suspiciously high test accuracy ({acc:.3f}): verify no post-outcome or derived columns leaked into features."
            )
        task_type: str = "classification"
        model_label = type(clf).__name__
    else:
        y_num = pd.to_numeric(y_raw, errors="coerce")
        valid_mask = y_num.notna()
        x_df = x_df.loc[valid_mask]
        y_num = y_num.loc[valid_mask]
        x_tr, x_te, y_tr, y_te = train_test_split(x_df, y_num, test_size=test_size, random_state=42)
        reg = RandomForestRegressor(n_estimators=60, max_depth=8, random_state=42) if len(x_tr) >= 40 else Ridge(alpha=1.0)
        pipe = Pipeline([("prep", preprocessor), ("model", reg)])
        pipe.fit(x_tr, y_tr)
        preds = pipe.predict(x_te)
        r2 = float(r2_score(y_te, preds))
        mae = float(mean_absolute_error(y_te, preds))
        metrics = {"r2": round(r2, 4), "mae": round(mae, 4)}
        if r2 >= 0.98:
            leakage_warnings.append(
                f"Suspiciously high test R2 ({r2:.3f}): verify predictors are known BEFORE '{target_column}' is observed."
            )
        task_type = "regression"
        model_label = type(reg).__name__

    # Extract top transformed feature importances
    importances: list[FeatureImportanceItem] = []
    try:
        feat_names = list(pipe.named_steps["prep"].get_feature_names_out())
        est = pipe.named_steps["model"]
        if hasattr(est, "feature_importances_"):
            raw_imp = np.asarray(est.feature_importances_, dtype=float)
        elif hasattr(est, "coef_"):
            coef_arr = np.asarray(est.coef_, dtype=float)
            raw_imp = np.mean(np.abs(coef_arr), axis=0) if coef_arr.ndim > 1 else np.abs(coef_arr)
        else:
            raw_imp = np.array([], dtype=float)
        pairs = sorted(zip(feat_names, raw_imp.tolist(), strict=False), key=lambda x: x[1], reverse=True)
        importances = [FeatureImportanceItem(feature=str(n), importance=round(float(v), 4)) for n, v in pairs[:10]]
    except Exception:
        importances = []

    return SupervisedResponse(
        available=True,
        target_column=target_column,
        task_type=task_type,  # type: ignore[arg-type]
        model_name=model_label,
        train_rows=len(x_tr),
        test_rows=len(x_te),
        metrics=metrics,
        feature_importances=importances,
        leakage_warnings=leakage_warnings,
        meta=AuditMetadata(
            session_id=session_id,
            table_id=table_id,
            rows_used=len(x_tr) + len(x_te),
            total_rows=profile.row_count,
            filters_applied=applied_desc,
            columns_used=list(dict.fromkeys([target_column, *candidate_cols, *filter_cols])),
            is_demo_data=profile.is_demo_data,
            calculation_description=(
                f"Split {len(x_tr)}/{len(x_te)} train/test strictly before imputation & scaling; "
                f"fit {model_label} baseline for '{target_column}'."
            ),
        ),
    )
