#!/usr/bin/env python
"""Create a separate dataset containing only verified placed-LUT records."""

from __future__ import annotations

import argparse
import csv
import json
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

from ml.scripts.parse_reports import DATASET_FIELDS, DEFAULT_DATASET_DIR, DEFAULT_REPORTS_DIR
from ml.scripts.validate_dataset import validate_dataset


DEFAULT_OUTPUT = DEFAULT_DATASET_DIR / "lut_verified" / "vlsi_metrics.csv"


def _write_json_atomic(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, delete=False
    ) as handle:
        temporary_path = Path(handle.name)
        json.dump(value, handle, indent=2)
    temporary_path.replace(path)


def prepare_lut_dataset(
    dataset_path: Path = DEFAULT_DATASET_DIR / "vlsi_metrics.csv",
    reports_dir: Path = DEFAULT_REPORTS_DIR,
    output_path: Path = DEFAULT_OUTPUT,
) -> dict[str, Any]:
    if dataset_path.resolve() == output_path.resolve():
        raise ValueError("The verified LUT dataset must not overwrite the source CSV.")

    validation = validate_dataset(dataset_path, reports_dir)
    if not validation["validation_passed"]:
        raise ValueError("The source dataset has duplicate records or invalid metric values.")
    eligible_keys = {
        (record["run_id"], record["design_name"])
        for record in validation["target_eligibility"]["lut_placed"]["eligible_records"]
    }
    eligibility_by_key = {
        (record["run_id"], record["design_name"]): record
        for record in validation["target_eligibility"]["lut_placed"]["records"]
    }
    verification_by_key = {
        (record["run_id"], record["design_name"]): record
        for record in validation["lut_source_verification"]["records"]
    }

    with dataset_path.open(newline="", encoding="utf-8") as handle:
        source_rows = list(csv.DictReader(handle))
    selected_rows = [
        row
        for row in source_rows
        if (row["run_id"], row["design_name"]) in eligible_keys
    ]
    if not selected_rows:
        raise ValueError("No source-verified, feature-complete placed-LUT records are eligible.")

    configuration_counts = Counter(
        (row["architecture"], row["adder_type"], row["bit_width"])
        for row in selected_rows
    )
    excluded_records: list[dict[str, Any]] = []
    exclusion_counts: Counter[str] = Counter()
    for row in source_rows:
        key = (row["run_id"], row["design_name"])
        if key in eligible_keys:
            continue
        eligibility = eligibility_by_key[key]
        verification = verification_by_key[key]
        reason = eligibility["reason"] or "not eligible for LUT training"
        exclusion_counts[reason] += 1
        excluded_records.append(
            {
                "run_id": row["run_id"],
                "design_name": row["design_name"],
                "reason": reason,
                "lut_source_verification": verification,
            }
        )

    report_audit_path = dataset_path.parent / "report_audit.jsonl"
    parse_summary_path = dataset_path.parent / "parse_summary.json"
    unmatched_reports: list[dict[str, Any]] = []
    if report_audit_path.is_file():
        with report_audit_path.open(encoding="utf-8") as handle:
            unmatched_reports = [
                {
                    "source_path": report["source_path"],
                    "expected_output": report["expected_output"],
                    "warnings": report["warnings"],
                }
                for line in handle
                if line.strip()
                for report in [json.loads(line)]
                if report["expected_output"] is not True
            ]
    parse_summary = (
        json.loads(parse_summary_path.read_text(encoding="utf-8"))
        if parse_summary_path.is_file()
        else None
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", newline="", encoding="utf-8", dir=output_path.parent, delete=False
    ) as handle:
        temporary_path = Path(handle.name)
        writer = csv.DictWriter(handle, fieldnames=DATASET_FIELDS)
        writer.writeheader()
        writer.writerows(selected_rows)
    temporary_path.replace(output_path)

    audit = {
        "source_dataset": str(dataset_path.resolve()),
        "reports_dir": str(reports_dir.resolve()),
        "output_dataset": str(output_path.resolve()),
        "target": "lut_placed",
        "target_definition": "Slice LUTs Used in the Vivado fully placed utilization report",
        "target_unit": "LUTs",
        "feature_columns": ["architecture", "adder_type", "bit_width"],
        "source_record_count": len(source_rows),
        "verified_training_record_count": len(selected_rows),
        "excluded_record_count": len(excluded_records),
        "lut_source_verified_count": validation["lut_source_verification"]["verified_count"],
        "lut_source_unverified_count": validation["lut_source_verification"]["unverified_count"],
        "lut_value_match_count": validation["lut_source_verification"]["lut_value_match_count"],
        "lut_value_mismatch_count": validation["lut_source_verification"]["lut_value_mismatch_count"],
        "distinct_input_configuration_count": len(configuration_counts),
        "repeated_input_configurations": [
            {
                "architecture": architecture,
                "adder_type": adder_type,
                "bit_width": bit_width,
                "record_count": count,
            }
            for (architecture, adder_type, bit_width), count in sorted(configuration_counts.items())
            if count > 1
        ],
        "lut_target_range": {
            "minimum": min(float(row["lut_placed"]) for row in selected_rows),
            "maximum": max(float(row["lut_placed"]) for row in selected_rows),
        },
        "exclusion_reason_counts": dict(sorted(exclusion_counts.items())),
        "excluded_records": excluded_records,
        "parser_report_audit": str(report_audit_path.resolve()) if report_audit_path.is_file() else None,
        "parser_summary": parse_summary,
        "unmatched_or_unconfirmed_reports": unmatched_reports,
        "limitations": [
            "Only placed LUT labels with a matching report, run metadata, design, device, and inference features are retained.",
            "Timing and power values are not used in this dataset or model.",
            "The verified records are individual Vivado runs; repeated runs are not independent physical designs.",
        ],
    }
    _write_json_atomic(output_path.parent / "lut_dataset_audit.json", audit)
    _write_json_atomic(output_path.parent / "source_validation_summary.json", validation)
    return audit


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET_DIR / "vlsi_metrics.csv")
    parser.add_argument("--reports-dir", type=Path, default=DEFAULT_REPORTS_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    print(json.dumps(prepare_lut_dataset(args.dataset, args.reports_dir, args.output), indent=2))


if __name__ == "__main__":
    main()
