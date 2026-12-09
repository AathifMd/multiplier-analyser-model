from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from backend.app.config import DATASET_DIR, MODELS_DIR, REPORTS_DIR
from ml.scripts.parse_reports import build_dataset
from ml.scripts.prepare_lut_dataset import prepare_lut_dataset
from ml.scripts.train_models import train_models
from ml.scripts.validate_dataset import validate_dataset

VERIFIED_DATASET_DIR = DATASET_DIR / "lut_verified"
VERIFIED_DATASET_PATH = VERIFIED_DATASET_DIR / "vlsi_metrics.csv"


def _read_csv(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        rows: list[dict[str, Any]] = []
        for row in csv.DictReader(handle):
            converted: dict[str, Any] = {}
            for key, value in row.items():
                if key == "source_files":
                    try:
                        converted[key] = json.loads(value or "[]")
                    except json.JSONDecodeError:
                        converted[key] = []
                elif value == "":
                    converted[key] = None
                elif key == "bit_width":
                    try:
                        converted[key] = int(value)
                    except ValueError:
                        converted[key] = value
                elif key in {
                    "lut_synth", "lut_placed", "registers_placed", "dsp_placed",
                    "bram_placed", "timing_wns_ns", "timing_tns_ns", "data_path_delay_ns",
                    "total_power_w", "dynamic_power_w", "static_power_w",
                }:
                    try:
                        converted[key] = float(value)
                    except ValueError:
                        converted[key] = value
                else:
                    converted[key] = value
            rows.append(converted)
    return rows


def dataset_summary() -> dict[str, Any]:
    path = VERIFIED_DATASET_PATH
    rows = _read_csv(path)
    validation_path = VERIFIED_DATASET_DIR / "validation_summary.json"
    manifest_path = MODELS_DIR / "manifest.json"
    validation = json.loads(validation_path.read_text(encoding="utf-8")) if validation_path.is_file() else None
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else None
    return {
        "sample_count": len(rows),
        "architecture_counts": _counts(rows, "architecture"),
        "adder_type_counts": _counts(rows, "adder_type"),
        "bit_width_counts": _counts(rows, "bit_width"),
        "target_coverage": {
            key: sum(row.get(key) is not None for row in rows)
            for key in (
                "lut_synth", "lut_placed", "timing_wns_ns", "timing_tns_ns",
                "data_path_delay_ns", "total_power_w",
            )
        },
        "validation": {
            "passed": validation["validation_passed"],
            "duplicate_key_count": validation["duplicate_key_count"],
            "invalid_value_count": validation["invalid_value_count"],
            "records_missing_inference_features": validation["records_missing_inference_features"],
            "target_eligibility": {
                key: {
                    "eligible_count": value["eligible_count"],
                    "ineligible_reasons": value["ineligible_reasons"],
                }
                for key, value in validation["target_eligibility"].items()
            },
        } if validation else None,
        "models": {
            key: {
                "status": value["status"],
                "reason": value.get("reason"),
                "selected_model": value.get("selected_model"),
                "holdout_metrics": value.get("holdout_metrics"),
                "eligible_samples": value.get("eligible_samples"),
            }
            for key, value in manifest.get("targets", {}).items()
        } if manifest else {},
    }


def _counts(rows: list[dict[str, Any]], key: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in rows:
        value = row.get(key)
        label = str(value) if value is not None else "Unknown"
        counts[label] = counts.get(label, 0) + 1
    return dict(sorted(counts.items()))


def dataset_records(offset: int, limit: int) -> dict[str, Any]:
    rows = _read_csv(VERIFIED_DATASET_PATH)
    return {
        "total": len(rows),
        "offset": offset,
        "limit": limit,
        "records": rows[offset : offset + limit],
    }


def build_and_train() -> dict[str, Any]:
    source_build_dir = DATASET_DIR / "source_rebuild"
    parsed = build_dataset(REPORTS_DIR, source_build_dir)
    lut_audit = prepare_lut_dataset(
        source_build_dir / "vlsi_metrics.csv",
        REPORTS_DIR,
        VERIFIED_DATASET_PATH,
    )
    validation = validate_dataset(VERIFIED_DATASET_PATH, REPORTS_DIR)
    validation_path = VERIFIED_DATASET_DIR / "validation_summary.json"
    validation_path.write_text(json.dumps(validation, indent=2), encoding="utf-8")
    models = train_models(
        VERIFIED_DATASET_PATH,
        validation_path,
        MODELS_DIR,
        REPORTS_DIR,
        ("lut_placed",),
    )
    return {
        "parse_summary": parsed,
        "lut_dataset_audit": lut_audit,
        "validation": {
            "validation_passed": validation["validation_passed"],
            "sample_count": validation["sample_count"],
            "duplicate_key_count": validation["duplicate_key_count"],
            "invalid_value_count": validation["invalid_value_count"],
            "target_eligibility": {
                key: value["eligible_count"]
                for key, value in validation["target_eligibility"].items()
            },
        },
        "models": {
            key: {
                "status": value["status"],
                "reason": value.get("reason"),
                "holdout_metrics": value.get("holdout_metrics"),
            }
            for key, value in models["targets"].items()
        },
    }
