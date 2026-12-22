"""ODS-23: Two baselines (Logistic Regression/RFM + Random Forest) on identical split & input."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

RANDOM_SEED = 42
TARGET_COLUMN = "label_non_renewal"

NUMERIC_FEATURES = [
    "recency_days",
    "frequency_90d",
    "monetary_total",
    "billing_cycle_days",
    "mrr_amount",
    "tenure_months",
    "auto_renew_enabled",
    "late_payments_180d",
    "support_tickets_90d",
    "usage_ratio_30d_vs_90d",
    "plan_downgrades_180d",
]
CATEGORICAL_FEATURES = ["plan_tier"]
ALL_FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES


def build_preprocessor() -> ColumnTransformer:
    return ColumnTransformer(
        transformers=[
            (
                "num",
                Pipeline(
                    [
                        ("imputer", SimpleImputer(strategy="median")),
                        ("scaler", StandardScaler()),
                    ]
                ),
                NUMERIC_FEATURES,
            ),
            (
                "cat",
                Pipeline(
                    [
                        ("imputer", SimpleImputer(strategy="most_frequent")),
                        ("onehot", OneHotEncoder(handle_unknown="ignore")),
                    ]
                ),
                CATEGORICAL_FEATURES,
            ),
        ]
    )


def find_best_f1_threshold(y_true: np.ndarray, y_prob: np.ndarray) -> float:
    best_thr, best_f1 = 0.5, -1.0
    for thr in np.linspace(0.10, 0.90, 81):
        score = f1_score(y_true, (y_prob >= thr).astype(int), zero_division=0)
        if score > best_f1:
            best_f1 = score
            best_thr = float(thr)
    return round(best_thr, 3)


def evaluate(y_true: np.ndarray, y_prob: np.ndarray, threshold: float) -> dict[str, float]:
    y_pred = (y_prob >= threshold).astype(int)
    return {
        "threshold": threshold,
        "pr_auc": round(float(average_precision_score(y_true, y_prob)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, y_prob)), 4),
        "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "brier_score": round(float(brier_score_loss(y_true, y_prob)), 4),
    }


def main() -> None:
    data_dir = Path("data/processed")
    train_df = pd.read_csv(data_dir / "train.csv")
    val_df = pd.read_csv(data_dir / "val.csv")
    test_df = pd.read_csv(data_dir / "test.csv")

    # Verify strict entity disjointness before training
    assert set(train_df["partner_id"]).isdisjoint(val_df["partner_id"])
    assert set(train_df["partner_id"]).isdisjoint(test_df["partner_id"])
    assert set(val_df["partner_id"]).isdisjoint(test_df["partner_id"])

    X_train, y_train = train_df[ALL_FEATURES], train_df[TARGET_COLUMN].to_numpy()
    X_val, y_val = val_df[ALL_FEATURES], val_df[TARGET_COLUMN].to_numpy()
    X_test, y_test = test_df[ALL_FEATURES], test_df[TARGET_COLUMN].to_numpy()

    baselines = {
        "baseline_1_logistic_regression_rfm": Pipeline(
            [
                ("prep", build_preprocessor()),
                (
                    "clf",
                    LogisticRegression(
                        max_iter=1000,
                        class_weight="balanced",
                        random_state=RANDOM_SEED,
                    ),
                ),
            ]
        ),
        "baseline_2_random_forest": Pipeline(
            [
                ("prep", build_preprocessor()),
                (
                    "clf",
                    RandomForestClassifier(
                        n_estimators=200,
                        max_depth=8,
                        min_samples_leaf=10,
                        class_weight="balanced",
                        random_state=RANDOM_SEED,
                        n_jobs=-1,
                    ),
                ),
            ]
        ),
    }

    results: dict[str, dict] = {
        "task": "ODS-23 (Two Baselines - Same Split & Input)",
        "features": ALL_FEATURES,
        "split_rows": {"train": len(train_df), "val": len(val_df), "test": len(test_df)},
        "models": {},
    }

    for name, model in baselines.items():
        model.fit(X_train, y_train)
        val_prob = model.predict_proba(X_val)[:, 1]
        test_prob = model.predict_proba(X_test)[:, 1]
        thr = find_best_f1_threshold(y_val, val_prob)

        results["models"][name] = {
            "val": evaluate(y_val, val_prob, thr),
            "test": evaluate(y_test, test_prob, thr),
        }

    out_path = Path("reports/baselines_metrics.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")

    print(json.dumps(results["models"], indent=2, ensure_ascii=False))
    print(f"\n[ODS-23] Saved metrics to {out_path}")


if __name__ == "__main__":
    main()
