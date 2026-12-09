#!/usr/bin/env python
"""Train only target models with sufficient, source-verified real observations."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import joblib
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.linear_model import Ridge

from ml.scripts.parse_reports import DEFAULT_DATASET_DIR, DEFAULT_REPORTS_DIR
from ml.scripts.validate_dataset import validate_dataset

FEATURE_COLUMNS = ["architecture", "adder_type", "bit_width"]
MINIMUM_SAMPLES = 20
MINIMUM_GROUPS = 6
MODELS_DIR = Path(__file__).resolve().parents[1] / "models" / "lut_verified"
TRAINABLE_TARGETS = ("lut_placed", "data_path_delay_ns", "total_power_w")
TARGET_METADATA = {
    "lut_placed": {
        "target_definition": "Slice LUTs Used in the Vivado fully placed utilization report",
        "target_unit": "LUTs",
    },
    "data_path_delay_ns": {
        "target_definition": "Vivado routed timing-summary data path delay",
        "target_unit": "ns",
    },
    "total_power_w": {
        "target_definition": "Vivado routed power report total on-chip power",
        "target_unit": "W",
    },
}


def _model_candidates() -> dict[str, Pipeline]:
    preprocess = ColumnTransformer(
        [
            ("categorical", OneHotEncoder(handle_unknown="ignore"), ["architecture", "adder_type"]),
            ("numeric", StandardScaler(), ["bit_width"]),
        ]
    )
    return {
        "random_forest": Pipeline(
            [
                ("features", preprocess),
                ("regressor", RandomForestRegressor(
                    n_estimators=300,
                    min_samples_leaf=2,
                    random_state=42,
                )),
            ]
        ),
        "ridge": Pipeline(
            [
                ("features", preprocess),
                ("regressor", Ridge(alpha=1.0)),
            ]
        ),
    }


def train_models(
    dataset_path: Path = DEFAULT_DATASET_DIR / "vlsi_metrics.csv",
    validation_path: Path = DEFAULT_DATASET_DIR / "validation_summary.json",
    models_dir: Path = MODELS_DIR,
    reports_dir: Path = DEFAULT_REPORTS_DIR,
    target_names: tuple[str, ...] = ("lut_placed",),
) -> dict[str, Any]:
    validation = validate_dataset(dataset_path, reports_dir)
    validation_path.parent.mkdir(parents=True, exist_ok=True)
    validation_path.write_text(json.dumps(validation, indent=2), encoding="utf-8")
    data = pd.read_csv(dataset_path)
    targets: dict[str, Any] = {}
    manifest_models: dict[str, Any] = {}
    unknown_targets = set(target_names) - set(TRAINABLE_TARGETS)
    if unknown_targets:
        raise ValueError(f"Unknown model targets requested: {sorted(unknown_targets)}")

    for target, eligibility in validation["target_eligibility"].items():
        target_metadata = {
            "target_column": target,
            **TARGET_METADATA.get(target, {}),
        }
        if target not in target_names:
            targets[target] = {
                "status": "unavailable",
                **target_metadata,
                "reason": "Training is disabled for this target in the LUT-only workflow.",
                "eligible_samples": eligibility["eligible_count"],
                "distinct_groups": eligibility["distinct_configuration_count"],
            }
            continue
        eligible_keys = {
            (item["run_id"], item["design_name"])
            for item in eligibility["eligible_records"]
        }
        subset = data[
            data.apply(
                lambda row: (row["run_id"], row["design_name"]) in eligible_keys,
                axis=1,
            )
        ].copy()
        group_labels = subset["architecture"].astype(str) + "|" + subset["adder_type"].astype(str)
        group_count = int(group_labels.nunique())
        if len(subset) < MINIMUM_SAMPLES or group_count < MINIMUM_GROUPS:
            targets[target] = {
                "status": "unavailable",
                **target_metadata,
                "reason": (
                    f"Requires at least {MINIMUM_SAMPLES} eligible observations and "
                    f"{MINIMUM_GROUPS} distinct architecture/adder groups; found "
                    f"{len(subset)} observations and {group_count} groups."
                ),
                "eligible_samples": len(subset),
                "distinct_groups": group_count,
            }
            continue

        split = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42)
        train_indices, test_indices = next(
            split.split(subset[FEATURE_COLUMNS], subset[target], groups=group_labels)
        )
        train_groups = set(group_labels.iloc[train_indices])
        test_groups = set(group_labels.iloc[test_indices])
        if train_groups.intersection(test_groups):
            raise RuntimeError("Grouped holdout split leaked architecture/adder groups.")
        X_train = subset.iloc[train_indices][FEATURE_COLUMNS]
        X_test = subset.iloc[test_indices][FEATURE_COLUMNS]
        y_train = subset.iloc[train_indices][target].astype(float)
        y_test = subset.iloc[test_indices][target].astype(float)
        if len(test_indices) < 2:
            targets[target] = {
                "status": "unavailable",
                **target_metadata,
                "reason": "Group-held-out evaluation produced fewer than two test samples.",
                "eligible_samples": len(subset),
                "distinct_groups": group_count,
            }
            continue

        candidate_scores: dict[str, dict[str, float]] = {}
        for name, candidate in _model_candidates().items():
            candidate.fit(X_train, y_train)
            predictions = candidate.predict(X_test)
            score = {
                "mae": float(mean_absolute_error(y_test, predictions)),
                "rmse": float(math.sqrt(mean_squared_error(y_test, predictions))),
                "r2": float(r2_score(y_test, predictions)) if y_test.nunique() > 1 else 0.0,
            }
            candidate_scores[name] = score
        selected_name = min(candidate_scores, key=lambda name: candidate_scores[name]["mae"])
        selected_model = _model_candidates()[selected_name]
        selected_model.fit(subset[FEATURE_COLUMNS], subset[target].astype(float))
        models_dir.mkdir(parents=True, exist_ok=True)
        model_path = models_dir / f"{target}_{selected_name}.joblib"
        joblib.dump(selected_model, model_path)
        supported_inputs = (
            subset[FEATURE_COLUMNS]
            .drop_duplicates()
            .astype({"bit_width": int})
            .to_dict(orient="records")
        )
        targets[target] = {
            "status": "trained",
            **target_metadata,
            "selected_model": selected_name,
            "model_path": str(model_path.resolve()),
            "eligible_samples": len(subset),
            "distinct_groups": group_count,
            "train_samples": len(train_indices),
            "test_samples": len(test_indices),
            "train_groups": len(train_groups),
            "test_groups": len(test_groups),
            "group_overlap_count": len(train_groups.intersection(test_groups)),
            "holdout_metrics": candidate_scores[selected_name],
            "candidate_metrics": candidate_scores,
            "evaluation": (
                "single grouped 80/20 holdout; all widths and runs for each "
                "architecture/adder pair are kept in one split"
            ),
            "supported_inputs": supported_inputs,
        }
        manifest_models[target] = targets[target]

    manifest = {
        "model_version": 2,
        "scikit_learn_version": sklearn.__version__,
        "dataset_path": str(dataset_path.resolve()),
        "sample_count": int(len(data)),
        "feature_columns": FEATURE_COLUMNS,
        "targets": targets,
        "models": manifest_models,
        "limitations": [
            "Predictions are supported only for observed architecture/adder/bit-width combinations.",
            "Holdout metrics come from one grouped split and are not a guarantee of generalization.",
            "This model build trains only targets with sufficient verified observations.",
        ],
    }
    models_dir.mkdir(parents=True, exist_ok=True)
    (models_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET_DIR / "vlsi_metrics.csv")
    parser.add_argument("--validation", type=Path, default=DEFAULT_DATASET_DIR / "validation_summary.json")
    parser.add_argument("--models-dir", type=Path, default=MODELS_DIR)
    parser.add_argument("--reports-dir", type=Path, default=DEFAULT_REPORTS_DIR)
    parser.add_argument(
        "--targets",
        nargs="+",
        choices=TRAINABLE_TARGETS,
        default=["lut_placed"],
    )
    args = parser.parse_args()
    print(
        json.dumps(
            train_models(
                args.dataset,
                args.validation,
                args.models_dir,
                args.reports_dir,
                tuple(args.targets),
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
