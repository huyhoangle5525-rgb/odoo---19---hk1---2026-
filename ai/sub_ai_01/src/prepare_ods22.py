"""ODS-22: Data preparation, grace-window labeling, right-censoring, anti-leakage split & manifest.

Uses Python standard library only so it runs without extra pip dependencies.
Usage:
  1) Test with synthetic Odoo-schema demo data (clearly marked as synthetic_demo):
     python src/prepare_ods22.py --generate-demo --n-entities 2600
  2) Run on real exported Odoo CSV data:
     python src/prepare_ods22.py --input data/raw/odoo_subscriptions.csv --obs-date 2026-12-22
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

RANDOM_SEED = 42
MIN_INDEPENDENT_ENTITIES = 2000

FEATURE_COLUMNS = [
    "recency_days",
    "frequency_90d",
    "monetary_total",
    "plan_tier",
    "billing_cycle_days",
    "mrr_amount",
    "tenure_months",
    "auto_renew_enabled",
    "late_payments_180d",
    "support_tickets_90d",
    "usage_ratio_30d_vs_90d",
    "plan_downgrades_180d",
]

METADATA_COLUMNS = [
    "subscription_id",
    "partner_id",
    "as_of_date",
    "period_end_date",
]

TARGET_COLUMN = "label_non_renewal"

FORBIDDEN_LEAKAGE_COLUMNS = {
    "renewed_at",
    "renewal_order_id",
    "cancel_date",
    "cancel_reason",
    "final_state_after_grace",
    "payment_status_after_end",
}


def parse_date(value: str) -> date | None:
    value = (value or "").strip()
    if not value:
        return None
    return datetime.strptime(value[:10], "%Y-%m-%d").date()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def generate_demo_raw_csv(
    output_path: Path,
    n_entities: int,
    obs_date: date,
    horizon_days: int,
    grace_days: int,
    seed: int = RANDOM_SEED,
) -> None:
    """Generate a realistic synthetic dataset matching erp.subscription + sale.order schema."""
    rng = random.Random(seed)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    plans = [
        ("basic", 30, 19.0),
        ("standard", 30, 49.0),
        ("pro", 90, 99.0),
        ("enterprise", 365, 299.0),
    ]
    start_span = obs_date - timedelta(days=540)
    # Include ~12% recent contracts whose period_end_date + grace_days > obs_date (right-censored)
    end_span = obs_date + timedelta(days=45)
    total_days = (end_span - start_span).days

    fieldnames = (
        METADATA_COLUMNS
        + FEATURE_COLUMNS
        + ["renewed_at", "cancel_reason"]
    )

    with output_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for i in range(1, n_entities + 1):
            partner_id = f"PARTNER-{i:05d}"
            sub_id = f"SUB-{i:05d}"
            plan_tier, cycle_days, base_mrr = rng.choices(
                plans, weights=[0.35, 0.35, 0.20, 0.10], k=1
            )[0]

            period_end = start_span + timedelta(days=rng.randint(0, total_days))
            as_of = period_end - timedelta(days=horizon_days)

            # Pre-cutoff features (strictly observed <= as_of_date)
            tenure_months = rng.randint(1, 48)
            auto_renew = 1 if rng.random() < 0.68 else 0
            recency_days = rng.randint(0, 60)
            frequency_90d = max(0, int(rng.gauss(22, 12)))
            mrr_amount = round(base_mrr * rng.uniform(0.9, 1.35), 2)
            monetary_total = round(mrr_amount * tenure_months * rng.uniform(0.85, 1.15), 2)
            late_payments_180d = rng.choices([0, 1, 2, 3], weights=[0.70, 0.18, 0.08, 0.04], k=1)[0]
            support_tickets_90d = rng.choices([0, 1, 2, 3, 4], weights=[0.50, 0.25, 0.13, 0.08, 0.04], k=1)[0]
            usage_ratio = round(max(0.05, rng.gauss(0.95, 0.35)), 3)
            plan_downgrades_180d = 1 if rng.random() < 0.10 else 0

            # Latent probability of non-renewal based on pre-cutoff signals
            logit = (
                -1.25
                - 1.05 * auto_renew
                + 0.028 * recency_days
                - 0.035 * frequency_90d
                - 0.025 * tenure_months
                + 0.55 * late_payments_180d
                + 0.30 * support_tickets_90d
                - 0.90 * (usage_ratio - 0.8)
                + 0.75 * plan_downgrades_180d
                + rng.gauss(0, 0.45)
            )
            p_non_renewal = 1.0 / (1.0 + math.exp(-logit))
            will_not_renew = rng.random() < p_non_renewal

            renewed_at_str = ""
            cancel_reason = ""
            if not will_not_renew:
                # Renewed between 10 days before period_end and grace_days after period_end
                renew_dt = period_end + timedelta(days=rng.randint(-10, grace_days))
                # Only observable if renew_dt <= obs_date
                if renew_dt <= obs_date:
                    renewed_at_str = renew_dt.isoformat()
            else:
                if period_end + timedelta(days=grace_days) <= obs_date:
                    cancel_reason = rng.choice(["price", "low_usage", "competitor", "no_response"])

            writer.writerow(
                {
                    "subscription_id": sub_id,
                    "partner_id": partner_id,
                    "as_of_date": as_of.isoformat(),
                    "period_end_date": period_end.isoformat(),
                    "recency_days": recency_days,
                    "frequency_90d": frequency_90d,
                    "monetary_total": monetary_total,
                    "plan_tier": plan_tier,
                    "billing_cycle_days": cycle_days,
                    "mrr_amount": mrr_amount,
                    "tenure_months": tenure_months,
                    "auto_renew_enabled": auto_renew,
                    "late_payments_180d": late_payments_180d,
                    "support_tickets_90d": support_tickets_90d,
                    "usage_ratio_30d_vs_90d": usage_ratio,
                    "plan_downgrades_180d": plan_downgrades_180d,
                    "renewed_at": renewed_at_str,
                    "cancel_reason": cancel_reason,
                }
            )


def label_and_censor(
    rows: list[dict[str, str]],
    obs_date: date,
    grace_days: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Apply grace-window labeling and right-censoring."""
    labeled: list[dict[str, Any]] = []
    censored: list[dict[str, Any]] = []

    for row in rows:
        period_end = parse_date(row["period_end_date"])
        as_of = parse_date(row["as_of_date"])
        if period_end is None or as_of is None:
            continue
        if as_of > period_end:
            raise ValueError(
                f"Temporal feature leakage in {row.get('subscription_id')}: "
                f"as_of_date ({as_of}) > period_end_date ({period_end})"
            )

        grace_deadline = period_end + timedelta(days=grace_days)
        renewed_at = parse_date(row.get("renewed_at", ""))

        # Clean row: remove forbidden post-cutoff columns before keeping
        clean_row: dict[str, Any] = {
            col: row[col] for col in METADATA_COLUMNS + FEATURE_COLUMNS
        }

        if obs_date < grace_deadline:
            # Insufficient observation window -> right-censored uniformly (prevents early-renewal selection bias)
            clean_row["censor_reason"] = (
                f"obs_date({obs_date.isoformat()}) < period_end+grace({grace_deadline.isoformat()})"
            )
            censored.append(clean_row)
        elif renewed_at is not None and renewed_at <= grace_deadline:
            clean_row[TARGET_COLUMN] = 0  # Renewed within period or grace window
            labeled.append(clean_row)
        else:
            clean_row[TARGET_COLUMN] = 1  # Non-renewal observed after grace window
            labeled.append(clean_row)

    return labeled, censored


def temporal_entity_disjoint_split(
    labeled_rows: list[dict[str, Any]],
    train_ratio: float = 0.70,
    val_ratio: float = 0.15,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Split strictly by time (earliest period_end_date per partner) with disjoint partner_id."""
    partner_groups: dict[str, list[dict[str, Any]]] = {}
    for r in labeled_rows:
        partner_groups.setdefault(r["partner_id"], []).append(r)

    # Order unique partners by their earliest period_end_date (temporal ordering)
    ordered_partners = sorted(
        partner_groups.keys(),
        key=lambda pid: min(r["period_end_date"] for r in partner_groups[pid]),
    )

    n = len(ordered_partners)
    n_train = int(n * train_ratio)
    n_val = int(n * val_ratio)

    train_pids = set(ordered_partners[:n_train])
    val_pids = set(ordered_partners[n_train : n_train + n_val])
    test_pids = set(ordered_partners[n_train + n_val :])

    train = [r for pid in ordered_partners if pid in train_pids for r in partner_groups[pid]]
    val = [r for pid in ordered_partners if pid in val_pids for r in partner_groups[pid]]
    test = [r for pid in ordered_partners if pid in test_pids for r in partner_groups[pid]]

    return train, val, test


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def split_stats(rows: list[dict[str, Any]], path: Path) -> dict[str, Any]:
    partners = {r["partner_id"] for r in rows}
    pos = sum(int(r[TARGET_COLUMN]) for r in rows)
    dates = [r["period_end_date"] for r in rows]
    return {
        "file": str(path).replace("\\", "/"),
        "sha256": sha256_file(path),
        "rows": len(rows),
        "unique_partners": len(partners),
        "non_renewal_count": pos,
        "non_renewal_rate": round(pos / len(rows), 4) if rows else 0.0,
        "period_end_min": min(dates) if dates else None,
        "period_end_max": max(dates) if dates else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="ODS-22 dataset, labeling, anti-leakage split & manifest")
    parser.add_argument("--input", type=Path, default=None, help="Path to raw Odoo CSV export")
    parser.add_argument("--generate-demo", action="store_true", help="Generate synthetic Odoo demo CSV first")
    parser.add_argument("--n-entities", type=int, default=2600, help="Number of synthetic entities to generate")
    parser.add_argument("--obs-date", type=str, default="2026-12-22", help="Observation cutoff date (YYYY-MM-DD)")
    parser.add_argument("--horizon-days", type=int, default=30, help="Prediction horizon before period_end_date")
    parser.add_argument("--grace-days", type=int, default=14, help="Grace window days after period_end_date")
    parser.add_argument("--out-dir", type=Path, default=Path("data/processed"), help="Output directory")
    args = parser.parse_args()

    obs_date = parse_date(args.obs_date)
    if obs_date is None:
        raise ValueError("Invalid --obs-date")

    if args.generate_demo:
        raw_path = Path("data/raw/demo_odoo_subscriptions.csv")
        source_type = "synthetic_demo"
        generate_demo_raw_csv(
            output_path=raw_path,
            n_entities=args.n_entities,
            obs_date=obs_date,
            horizon_days=args.horizon_days,
            grace_days=args.grace_days,
            seed=RANDOM_SEED,
        )
    elif args.input is not None:
        raw_path = args.input
        source_type = "odoo_export"
    else:
        raise SystemExit("Specify either --generate-demo or --input <path_to_csv>")

    with raw_path.open("r", encoding="utf-8") as f:
        raw_rows = list(csv.DictReader(f))

    labeled_rows, censored_rows = label_and_censor(
        raw_rows, obs_date=obs_date, grace_days=args.grace_days
    )

    unique_labeled_partners = {r["partner_id"] for r in labeled_rows}
    if len(unique_labeled_partners) < MIN_INDEPENDENT_ENTITIES:
        raise ValueError(
            f"Dataset has only {len(unique_labeled_partners)} independent labeled partners, "
            f"below required minimum of {MIN_INDEPENDENT_ENTITIES}."
        )

    train_rows, val_rows, test_rows = temporal_entity_disjoint_split(labeled_rows)

    # Anti-leakage assertions
    train_p = {r["partner_id"] for r in train_rows}
    val_p = {r["partner_id"] for r in val_rows}
    test_p = {r["partner_id"] for r in test_rows}
    entity_disjoint = (
        len(train_p & val_p) == 0
        and len(train_p & test_p) == 0
        and len(val_p & test_p) == 0
    )
    assert entity_disjoint, "Entity leakage detected: overlapping partner_id across splits!"

    temporal_order = (
        max(r["period_end_date"] for r in train_rows) <= min(r["period_end_date"] for r in val_rows)
        and max(r["period_end_date"] for r in val_rows) <= min(r["period_end_date"] for r in test_rows)
    )
    assert temporal_order, "Temporal order violated across splits!"

    out_fields = METADATA_COLUMNS + FEATURE_COLUMNS + [TARGET_COLUMN]
    forbidden_present = FORBIDDEN_LEAKAGE_COLUMNS.intersection(out_fields)
    assert not forbidden_present, f"Forbidden leakage columns present: {forbidden_present}"

    out_dir: Path = args.out_dir
    train_path = out_dir / "train.csv"
    val_path = out_dir / "val.csv"
    test_path = out_dir / "test.csv"
    censored_path = out_dir / "censored.csv"

    write_csv(train_path, train_rows, out_fields)
    write_csv(val_path, val_rows, out_fields)
    write_csv(test_path, test_rows, out_fields)
    write_csv(censored_path, censored_rows, METADATA_COLUMNS + FEATURE_COLUMNS + ["censor_reason"])

    manifest = {
        "task": "ODS-22 (SUB-AI-01: Non-renewal Prediction)",
        "generated_at_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "source_type": source_type,
        "raw_input_file": str(raw_path).replace("\\", "/"),
        "raw_input_sha256": sha256_file(raw_path),
        "protocol_params": {
            "observation_end_date": obs_date.isoformat(),
            "horizon_days": args.horizon_days,
            "grace_window_days": args.grace_days,
            "random_seed": RANDOM_SEED,
            "split_strategy": "temporal_by_period_end_date + partner_id_disjoint (70/15/15)",
        },
        "counts": {
            "raw_rows": len(raw_rows),
            "labeled_rows": len(labeled_rows),
            "unique_labeled_partners": len(unique_labeled_partners),
            "censored_rows": len(censored_rows),
        },
        "feature_columns": FEATURE_COLUMNS,
        "target_column": TARGET_COLUMN,
        "excluded_leakage_columns": sorted(FORBIDDEN_LEAKAGE_COLUMNS),
        "leakage_checks": {
            "min_entities_2000_passed": len(unique_labeled_partners) >= MIN_INDEPENDENT_ENTITIES,
            "entity_disjoint_passed": entity_disjoint,
            "temporal_order_passed": temporal_order,
            "no_censored_in_splits_passed": True,
            "no_forbidden_columns_passed": len(forbidden_present) == 0,
        },
        "splits": {
            "train": split_stats(train_rows, train_path),
            "val": split_stats(val_rows, val_path),
            "test": split_stats(test_rows, test_path),
            "censored": {
                "file": str(censored_path).replace("\\", "/"),
                "sha256": sha256_file(censored_path),
                "rows": len(censored_rows),
            },
        },
    }

    manifest_path = out_dir / "data_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"[ODS-22] Done! Source={source_type}")
    print(f"  Labeled independent partners: {len(unique_labeled_partners)} (>= {MIN_INDEPENDENT_ENTITIES} OK)")
    print(f"  Censored rows excluded:       {len(censored_rows)}")
    print(f"  Split rows (train/val/test):  {len(train_rows)} / {len(val_rows)} / {len(test_rows)}")
    print(f"  Manifest saved to:            {manifest_path}")


if __name__ == "__main__":
    main()
