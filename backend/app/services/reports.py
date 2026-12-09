from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

from ml.scripts.parse_reports import (
    _run_metadata,
    classify_report,
    discover_reports,
    parse_report,
    parse_report_text,
)


def scan_reports(reports_dir: Path) -> dict[str, Any]:
    if not reports_dir.is_dir():
        raise FileNotFoundError(f"Vivado report directory not found: {reports_dir}")
    paths = discover_reports(reports_dir)
    statuses: Counter[str] = Counter()
    types: Counter[str] = Counter()
    expected_count = 0
    unmatched_count = 0
    for path in paths:
        report = parse_report(path, reports_dir)
        metadata_path = path.parent / "gen_run.xml"
        expected_outputs: set[str] = set()
        if metadata_path.is_file():
            expected_outputs = _run_metadata(path.parent)["expected_outputs"]
        expected = path.name in expected_outputs if expected_outputs else None
        statuses[report["parse_status"]] += 1
        types[report["report_type"]] += 1
        expected_count += expected is True
        unmatched_count += expected is False
    return {
        "report_count": len(paths),
        "report_type_counts": dict(sorted(types.items())),
        "parse_status_counts": dict(sorted(statuses.items())),
        "declared_output_count": expected_count,
        "unmatched_report_count": unmatched_count,
        "run_folder_count": len({path.parent.parent for path in paths}),
        "limitations": [
            "Report inventory does not modify source reports.",
            "Unmatched report files are counted but are not eligible for dataset consolidation.",
        ],
    }


def analyze_uploaded_report(file_name: str, text: str) -> dict[str, Any]:
    classification = classify_report(Path(file_name), text)
    if classification is None or classification[0] not in {
        "utilization",
        "timing_summary",
        "power",
    }:
        raise ValueError(
            "Supported uploads are Vivado utilization, timing summary, or power reports."
        )
    parsed = parse_report_text(file_name, text, classification=classification)
    if parsed["parse_status"] in {"unclassified", "needs_review"}:
        detail = " ".join(parsed["warnings"]) or "The report format is not supported."
        raise ValueError(detail)
    report_type = {
        "utilization": "Utilization",
        "timing_summary": "Timing",
        "power": "Power",
    }.get(parsed["report_type"], "Vivado report")
    resource_metrics = parsed["resources"]

    def resource(name: str) -> dict[str, float | None]:
        metric = resource_metrics.get(name)
        if not metric:
            return {"value": None, "utilization": None}
        raw_utilization = metric.get("utilization_raw")
        utilization = None
        if raw_utilization:
            try:
                utilization = float(str(raw_utilization).strip().rstrip("%"))
            except ValueError:
                utilization = None
        return {"value": metric.get("used"), "utilization": utilization}

    timing_values = parsed["timing"]
    power_values = parsed["power"]

    def power_value(value: float | None) -> str | None:
        return f"{value:g} W" if value is not None else None

    resources = {
        "lut": resource("lut"),
        "registers": resource("registers"),
        "dsp": resource("dsp"),
        "bram": resource("bram"),
    }
    timing = {
        "clockPeriod": None,
        "delay": timing_values["data_path_delay_ns"],
        "setupSlack": timing_values["wns_ns"],
        "holdSlack": None,
        "maxFrequency": None,
    }
    power = {
        "total": power_value(power_values["total_power_w"]),
        "dynamic": power_value(power_values["dynamic_power_w"]),
        "static": power_value(power_values["static_power_w"]),
    }
    return {
        "fileName": Path(file_name).name,
        "reportType": report_type,
        "architecture": {
            "array_multiplier": "Array",
            "braun_multiplier": "Braun",
        }.get((parsed["design_name"] or "").lower()),
        "bitWidth": None,
        "device": parsed["device"],
        "resources": resources,
        "timing": timing,
        "power": power,
        "availability": {
            "hasResources": any(metric["value"] is not None for metric in resources.values()),
            "hasTiming": any(value is not None for value in timing.values()),
            "hasPower": any(value is not None for value in power.values()),
        },
        "warnings": parsed["warnings"],
    }
