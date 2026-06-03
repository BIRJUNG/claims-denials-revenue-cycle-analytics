from __future__ import annotations

import argparse
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from claims_denials_rcm.config import load_config
from claims_denials_rcm.db import connect, create_schemas, table_exists


@dataclass
class ModelResult:
    name: str
    model_type: str
    pipeline: Pipeline
    scores: np.ndarray
    metrics: dict[str, float]
    feature_importance: pd.DataFrame


def _preprocessor(df: pd.DataFrame, target: str) -> tuple[ColumnTransformer, list[str], list[str]]:
    feature_cols = [c for c in df.columns if c not in {target, "entity_key", "entity_id"}]
    numeric = [
        c
        for c in feature_cols
        if pd.api.types.is_numeric_dtype(df[c]) or pd.api.types.is_bool_dtype(df[c])
    ]
    categorical = [c for c in feature_cols if c not in numeric]
    preprocessor = ColumnTransformer(
        transformers=[
            ("num", Pipeline([("imputer", SimpleImputer(strategy="median")), ("scaler", StandardScaler())]), numeric),
            ("cat", Pipeline([("imputer", SimpleImputer(strategy="most_frequent")), ("onehot", OneHotEncoder(handle_unknown="ignore"))]), categorical),
        ]
    )
    return preprocessor, feature_cols, categorical + numeric


def _safe_auc(y_true: pd.Series, scores: np.ndarray) -> float:
    if len(set(y_true.astype(int))) < 2:
        return float("nan")
    return float(roc_auc_score(y_true, scores))


def _train_binary_model(df: pd.DataFrame, target: str, name: str, test_size: float, top_k_share: float) -> ModelResult:
    preprocessor, feature_cols, _ = _preprocessor(df, target)
    x = df[feature_cols]
    y = df[target].astype(int)
    stratify = y if y.nunique() > 1 and y.value_counts().min() >= 2 else None
    x_train, x_test, y_train, y_test = train_test_split(
        x,
        y,
        test_size=test_size,
        random_state=42,
        stratify=stratify,
    )

    candidates = [
        (
            "logistic_regression",
            LogisticRegression(max_iter=1000, class_weight="balanced"),
        ),
        (
            "random_forest",
            RandomForestClassifier(n_estimators=180, min_samples_leaf=8, random_state=42, class_weight="balanced_subsample"),
        ),
    ]

    best: ModelResult | None = None
    for model_type, estimator in candidates:
        pipe = Pipeline([("prep", preprocessor), ("model", estimator)])
        pipe.fit(x_train, y_train)
        test_scores = pipe.predict_proba(x_test)[:, 1]
        threshold = np.quantile(test_scores, 1 - top_k_share)
        top_k_pred = test_scores >= threshold
        metrics = {
            "roc_auc": _safe_auc(y_test, test_scores),
            "pr_auc": float(average_precision_score(y_test, test_scores)),
            "precision_at_k": float(precision_score(y_test, top_k_pred, zero_division=0)),
            "recall_at_k": float(recall_score(y_test, top_k_pred, zero_division=0)),
            "top_k_share": float(top_k_share),
        }
        all_scores = pipe.predict_proba(x)[:, 1]
        importance = _feature_importance(pipe)
        result = ModelResult(name=name, model_type=model_type, pipeline=pipe, scores=all_scores, metrics=metrics, feature_importance=importance)
        if best is None or np.nan_to_num(metrics["pr_auc"]) > np.nan_to_num(best.metrics["pr_auc"]):
            best = result

    if best is None:
        raise RuntimeError(f"Unable to train {name}")
    return best


def _feature_importance(pipe: Pipeline) -> pd.DataFrame:
    prep = pipe.named_steps["prep"]
    model = pipe.named_steps["model"]
    feature_names = prep.get_feature_names_out()
    if hasattr(model, "feature_importances_"):
        values = model.feature_importances_
    elif hasattr(model, "coef_"):
        values = np.abs(model.coef_[0])
    else:
        values = np.zeros(len(feature_names))
    out = pd.DataFrame({"feature": feature_names, "importance": values})
    return out.sort_values("importance", ascending=False).head(25).reset_index(drop=True)


def _write_df(con, qualified_name: str, df: pd.DataFrame) -> None:
    view_name = qualified_name.replace(".", "_") + "_df"
    con.register(view_name, df)
    con.execute(f"CREATE OR REPLACE TABLE {qualified_name} AS SELECT * FROM {view_name}")
    con.unregister(view_name)


def run(config_path: str) -> None:
    cfg = load_config(config_path)
    con = connect(cfg.database_path)
    create_schemas(con)

    if not table_exists(con, "gold", "fact_denial"):
        raise RuntimeError("Missing simulated facts. Run claims_denials_rcm.simulate_denials first.")

    test_size = float(cfg.models.get("test_size", 0.25))
    top_k_share = float(cfg.models.get("top_k_share", 0.10))

    con.execute(
        """
        CREATE OR REPLACE TABLE ml.claim_denial_features AS
        SELECT
            c.claim_key AS entity_key,
            c.claim_id AS entity_id,
            c.claim_type,
            s.service_line,
            s.service_type,
            c.submitted_amount,
            c.allowed_amount,
            c.expected_payment_amount,
            pr.specialty_group AS provider_specialty,
            i.issuer_name,
            p.metal_level,
            p.network_type,
            c.network_status,
            m.age_band,
            m.risk_segment,
            m.coverage_status,
            c.prior_auth_required_flag,
            c.prior_auth_present_flag,
            c.documentation_required_flag,
            c.documentation_present_flag,
            c.timely_filing_flag,
            c.duplicate_claim_flag,
            c.diagnosis_procedure_mismatch_flag,
            COALESCE(b.denial_rate, 0.19) AS payer_benchmark_denial_rate,
            c.claim_status = 'Denied' AS denied_flag
        FROM gold.fact_claim c
        JOIN gold.dim_service s ON c.service_key = s.service_key
        JOIN gold.dim_provider pr ON c.provider_key = pr.provider_key
        JOIN gold.dim_issuer i ON c.issuer_key = i.issuer_key
        JOIN gold.dim_plan p ON c.plan_key = p.plan_key
        JOIN gold.dim_member_simulated m ON c.member_key = m.member_key
        LEFT JOIN gold.fact_denial_benchmark b
            ON c.plan_key = b.plan_key
            AND c.network_status = b.network_status
        """
    )

    claim_df = con.execute("SELECT * FROM ml.claim_denial_features").df()
    claim_model = _train_binary_model(claim_df.drop(columns=["entity_key", "entity_id"]), "denied_flag", "claim_denial_risk", test_size, top_k_share)
    claim_scores = claim_df[["entity_key", "entity_id"]].copy()
    claim_scores["denial_risk_probability"] = claim_model.scores
    claim_scores["risk_tier"] = pd.cut(
        claim_scores["denial_risk_probability"],
        bins=[-0.01, 0.35, 0.65, 1.0],
        labels=["Low", "Moderate", "High"],
    ).astype(str)
    _write_df(con, "ml.claim_denial_scores", claim_scores)

    con.execute(
        """
        CREATE OR REPLACE TABLE ml.appeal_success_features AS
        SELECT
            a.denial_key AS entity_key,
            c.claim_id AS entity_id,
            dr.denial_reason_category,
            d.denied_amount,
            s.service_line,
            i.issuer_name,
            p.metal_level,
            c.network_status,
            dr.preventable_flag,
            dr.appealable_flag,
            d.days_to_denial,
            a.appeal_probability,
            a.appeal_success_probability AS simulated_business_probability,
            a.success_random < a.appeal_success_probability AS appeal_success_flag
        FROM sim.appeal_candidates a
        JOIN gold.fact_denial d ON a.denial_key = d.denial_key
        JOIN gold.fact_claim c ON d.claim_key = c.claim_key
        JOIN gold.dim_denial_reason dr ON d.denial_reason_key = dr.denial_reason_key
        JOIN gold.dim_service s ON c.service_key = s.service_key
        JOIN gold.dim_issuer i ON c.issuer_key = i.issuer_key
        JOIN gold.dim_plan p ON c.plan_key = p.plan_key
        """
    )

    appeal_df = con.execute("SELECT * FROM ml.appeal_success_features").df()
    appeal_model = _train_binary_model(appeal_df.drop(columns=["entity_key", "entity_id"]), "appeal_success_flag", "appeal_success", test_size, top_k_share)
    appeal_scores = appeal_df[["entity_key", "entity_id"]].copy()
    appeal_scores["appeal_success_probability"] = appeal_model.scores
    appeal_scores["priority_tier"] = pd.cut(
        appeal_scores["appeal_success_probability"],
        bins=[-0.01, 0.30, 0.55, 1.0],
        labels=["Low", "Moderate", "High"],
    ).astype(str)
    _write_df(con, "ml.appeal_success_scores", appeal_scores)

    metric_rows = []
    for result in [claim_model, appeal_model]:
        for metric_name, metric_value in result.metrics.items():
            metric_rows.append(
                {
                    "model_name": result.name,
                    "model_type": result.model_type,
                    "metric_name": metric_name,
                    "metric_value": metric_value,
                }
            )
    _write_df(con, "ml.model_metrics", pd.DataFrame(metric_rows))

    importance = pd.concat(
        [
            claim_model.feature_importance.assign(model_name="claim_denial_risk", model_type=claim_model.model_type),
            appeal_model.feature_importance.assign(model_name="appeal_success", model_type=appeal_model.model_type),
        ],
        ignore_index=True,
    )
    _write_df(con, "ml.model_feature_importance", importance)

    print("Model training complete")
    print(con.execute("SELECT * FROM ml.model_metrics ORDER BY model_name, metric_name").df().to_string(index=False))
    con.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Train denial risk and appeal success models.")
    parser.add_argument("--config", required=True)
    args = parser.parse_args()
    run(args.config)


if __name__ == "__main__":
    main()
