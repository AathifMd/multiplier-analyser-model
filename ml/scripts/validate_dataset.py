#!/usr/bin/env python
"""Validate consolidated Vivado data and determine target-specific eligibility."""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

from ml.scripts.parse_reports import (
    DEFAULT_DATASET_DIR,
    DEFAULT_REPORTS_DIR,
    _run_metadata,
    parse_report,
)

FEATURE_FIELDS = ("architecture", "adder_type", "bit_width", "device")
NUMERIC_FIELDS = (
    "lut_synth",
    "lut_placed",
    "registers_placed",
    "dsp_placed",
    "bram_placed",
    "timing_wns_ns",
    "timing_tns_ns",
    "data_path_delay_ns",
    "total_power_w",
    "dynamic_power_w",
    "static_power_w",
)
NONNEGATIVE_FIELDS = {
    "lut_synth",
    "lut_placed",
    "registers_placed",
    "dsp_placed",
    "bram_placed",
    "data_path_delay_ns",
    "total_power_w",
    "dynamic_power_w",
    "static_power_w",
}
TARGET_SOURCES = {
    "lut_placed": "_utilization_placed.rpt",
    "data_path_delay_ns": "_timing_summary_routed.rpt",
    "total_power_w": "_power_routed.rpt",
}
UNSAFE_NOTE_PATTERN = re.compile(
    r"mismatch|ambiguous|multiple matching reports|metadata is unavailable|"
    r"metadata could not be parsed|no run metadata confirms|report design differs",
    re.IGNORECASE,
)


def _number(value: str | None) -> float | None:
    if value is None or not value.strip():
        return None
    try:
        number = float(value)
    except ValueError:
        return math.nan
    return number


def _normalized_device(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower()).removeprefix("xc")


def _verify_lut_source(row: dict[str, str], reports_dir: Path) -> dict[str, Any]:
    result: dict[str, Any] = {
        "run_id": row.get("run_id", ""),
        "design_name": row.get("design_name", ""),
        "verified": False,
        "lut_value_matches_report": False,
        "report_path": None,
        "dataset_lut_placed": _number(row.get("lut_placed")),
        "report_lut_placed": None,
        "reason": None,
    }

    try:
        sources = json.loads(row.get("source_files", "[]"))
    except json.JSONDecodeError:
        result["reason"] = "source_files is not valid JSON"
        return result
    if not isinstance(sources, list) or not all(isinstance(source, str) for source in sources):
        result["reason"] = "source_files must be a JSON list of report paths"
        return result

    expected_relative = (
        Path(row.get("run_id", ""))
        / "impl_1"
        / f"{row.get('design_name', '')}_utilization_placed.rpt"
    )
    matching_sources = [
        source
        for source in sources
        if Path(source).as_posix().casefold() == expected_relative.as_posix().casefold()
    ]
    if len(matching_sources) != 1:
        result["reason"] = (
            "placed utilization report association is missing or ambiguous"
        )
        return result

    report_path = (reports_dir / Path(matching_sources[0])).resolve()
    result["report_path"] = matching_sources[0]
    try:
        report_path.relative_to(reports_dir.resolve())
    except ValueError:
        result["reason"] = "placed utilization report path escapes the configured report tree"
        return result
    if not report_path.is_file():
        result["reason"] = "placed utilization report is unavailable"
        return result

    metadata = _run_metadata(reports_dir / row.get("run_id", "") / "impl_1")
    if not metadata["expected_outputs"]:
        result["reason"] = "implementation gen_run.xml does not verify report provenance"
        return result
    if report_path.name not in metadata["expected_outputs"]:
        result["reason"] = "placed utilization report is not declared by implementation gen_run.xml"
        return result
    dataset_device = row.get("device", "").strip()

    parsed = parse_report(report_path, reports_dir)
    if parsed["parse_status"] != "parsed" or parsed["report_type"] != "utilization":
        result["reason"] = "placed utilization report could not be parsed as a valid Vivado report"
        return result
    if parsed["implementation_stage"] != "placed":
        result["reason"] = "source report is not classified as placed utilization"
        return result
    if parsed["design_name"] != row.get("design_name"):
        result["reason"] = "placed utilization report design does not match the dataset row"
        return result
    report_device = parsed.get("device")
    if dataset_device and report_device and _normalized_device(report_device) != _normalized_device(dataset_device):
        result["reason"] = "placed utilization report device does not match the dataset row"
        return result

    lut_metric = parsed["resources"]["lut"]
    report_lut = lut_metric["used"] if lut_metric else None
    result["report_lut_placed"] = report_lut
    dataset_lut = result["dataset_lut_placed"]
    if dataset_lut is None or not math.isfinite(dataset_lut) or dataset_lut < 0:
        result["reason"] = "dataset placed LUT value is missing or invalid"
        return result
    if report_lut is None or not math.isfinite(report_lut) or report_lut < 0:
        result["reason"] = "placed LUT count is absent or invalid in the source report"
        return result
    if not math.isclose(dataset_lut, report_lut, rel_tol=0, abs_tol=1e-9):
        result["reason"] = "dataset placed LUT value does not match the source report"
        return result
    result["lut_value_matches_report"] = True

    if metadata["top_module"] != row.get("design_name"):
        result["reason"] = "implementation gen_run.xml does not confirm the report design"
        return result

    metadata_values = {
        "architecture": metadata["architecture"],
        "adder_type": metadata["adder_type"],
        "bit_width": metadata["bit_width"],
    }
    for field, expected in metadata_values.items():
        actual = row.get(field, "").strip()
        if expected is None or not actual:
            result["reason"] = f"{field} is missing or ambiguous in source metadata"
            return result
        if field == "bit_width":
            try:
                matches = int(actual) == expected
            except ValueError:
                matches = False
        else:
            matches = actual.casefold() == str(expected).casefold()
        if not matches:
            result["reason"] = f"dataset {field} does not match implementation source metadata"
            return result

    source_device = metadata.get("device")
    if not source_device or not dataset_device:
        result["reason"] = "device is missing from dataset or implementation source metadata"
        return result
    if _normalized_device(source_device) != _normalized_device(dataset_device):
        result["reason"] = "dataset device does not match implementation source metadata"
        return result

    result["verified"] = True
    return result


def validate_dataset(
    dataset_path: Path = DEFAULT_DATASET_DIR / "vlsi_metrics.csv",
    reports_dir: Path = DEFAULT_REPORTS_DIR,
) -> dict[str, Any]:
    if not dataset_path.is_file():
        raise FileNotFoundError(f"Dataset CSV not found: {dataset_path}")
    reports_dir = reports_dir.resolve()

    with dataset_path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))

    duplicate_keys: list[str] = []
    seen: set[tuple[str, str]] = set()
    invalid_values: list[dict[str, str]] = []
    missing_counts: Counter[str] = Counter()
    for row in rows:
        key = (row.get("run_id", ""), row.get("design_name", ""))
        if key in seen:
            duplicate_keys.append(f"{key[0]}:{key[1]}")
        seen.add(key)
        for field in ("run_id", "design_name", *FEATURE_FIELDS):
            if not row.get(field, "").strip():
                missing_counts[field] += 1
        for field in NUMERIC_FIELDS:
            value = _number(row.get(field))
            if value is None:
                missing_counts[field] += 1
            elif not math.isfinite(value) or (
                field in NONNEGATIVE_FIELDS and value < 0
            ):
                invalid_values.append(
                    {
                        "run_id": key[0],
                        "design_name": key[1],
                        "field": field,
                        "value": row.get(field, ""),
                    }
                )

    lut_source_verification = [
        _verify_lut_source(row, reports_dir) for row in rows
    ]
    targets: dict[str, dict[str, Any]] = {}
    for target, suffix in TARGET_SOURCES.items():
        eligible: list[dict[str, str]] = []
        record_results: list[dict[str, Any]] = []
        ineligible_reasons: Counter[str] = Counter()
        for index, row in enumerate(rows):
            reason: str | None = None
            value = _number(row.get(target))
            if value is None or not math.isfinite(value):
                reason = "target value is missing or invalid"
            elif target in NONNEGATIVE_FIELDS and value < 0:
                reason = "target value is negative"
            elif target == "total_power_w" and row.get("power_confidence") != "High":
                reason = "power report confidence is not high"
            else:
                missing_features = [
                    name for name in FEATURE_FIELDS if not row.get(name, "").strip()
                ]
                if missing_features:
                    reason = "required inference features are missing"

            if reason is None and target == "lut_placed":
                verification = lut_source_verification[index]
                if not verification["verified"]:
                    reason = verification["reason"] or "LUT source report could not be verified"
            elif reason is None:
                try:
                    width = int(row["bit_width"])
                except (TypeError, ValueError):
                    reason = "bit width is invalid"
                else:
                    if width <= 0:
                        reason = "bit width is invalid"

            if reason is None and UNSAFE_NOTE_PATTERN.search(row.get("notes", "")):
                reason = "provenance or metadata conflict needs review"

            if reason is None and target != "lut_placed":
                try:
                    source_files = json.loads(row.get("source_files", "[]"))
                except json.JSONDecodeError:
                    source_files = []
                expected_report = f"{row.get('design_name', '')}{suffix}"
                matching_sources = [
                    source
                    for source in source_files
                    if Path(source).name.lower() == expected_report.lower()
                    and (reports_dir / Path(source)).is_file()
                ]
                if not matching_sources:
                    reason = "matching source report is unavailable"

            record = {
                "run_id": row["run_id"],
                "design_name": row["design_name"],
            }
            if reason is None:
                eligible.append(record)
                record_results.append({**record, "eligible": True, "reason": None})
            else:
                ineligible_reasons[reason] += 1
                record_results.append({**record, "eligible": False, "reason": reason})

        eligible_keys = {
            (item["run_id"], item["design_name"])
            for item in eligible
        }
        unique_groups = {
            (
                row["architecture"],
                row["adder_type"],
                row["bit_width"],
            )
            for row in rows
            if (row["run_id"], row["design_name"]) in eligible_keys
        }
        targets[target] = {
            "eligible_count": len(eligible),
            "distinct_configuration_count": len(unique_groups),
            "eligible_records": eligible,
            "records": record_results,
            "ineligible_reasons": dict(ineligible_reasons),
        }

    feature_metadata_complete = not any(
        missing_counts[field] for field in ("run_id", "design_name", *FEATURE_FIELDS)
    )
    return {
        "dataset_path": str(dataset_path.resolve()),
        "reports_dir": str(reports_dir.resolve()),
        "sample_count": len(rows),
        "duplicate_key_count": len(duplicate_keys),
        "duplicate_keys": duplicate_keys,
        "missing_value_counts": dict(sorted(missing_counts.items())),
        "invalid_value_count": len(invalid_values),
        "invalid_values": invalid_values,
        "feature_metadata_complete": feature_metadata_complete,
        "validation_passed": (
            bool(rows)
            and not duplicate_keys
            and not invalid_values
        ),
        "records_missing_inference_features": sum(
            1
            for row in rows
            if any(not row.get(field, "").strip() for field in FEATURE_FIELDS)
        ),
        "lut_source_verification": {
            "verified_count": sum(item["verified"] for item in lut_source_verification),
            "unverified_count": sum(not item["verified"] for item in lut_source_verification),
            "lut_value_match_count": sum(
                item["lut_value_matches_report"] for item in lut_source_verification
            ),
            "lut_value_mismatch_count": sum(
                item["report_lut_placed"] is not None
                and item["dataset_lut_placed"] is not None
                and not item["lut_value_matches_report"]
                for item in lut_source_verification
            ),
            "records": lut_source_verification,
        },
        "target_eligibility": targets,
        "limitations": [
            "Rows missing architecture, adder, or width metadata remain in the audited CSV but are excluded from model eligibility.",
            "Eligibility is assessed independently for each target; missing timing and low-confidence power do not disqualify a source-verified LUT label.",
            "Outlier review should be performed before extrapolating beyond observed configurations.",
            "A single consolidated record per run/design is not an independent repeated measurement.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET_DIR / "vlsi_metrics.csv")
    parser.add_argument("--reports-dir", type=Path, default=DEFAULT_REPORTS_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_DATASET_DIR / "validation_summary.json")
    args = parser.parse_args()
    summary = validate_dataset(args.dataset, args.reports_dir)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
