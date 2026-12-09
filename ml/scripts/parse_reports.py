#!/usr/bin/env python
"""Parse Vivado reports without modifying the source report tree."""

from __future__ import annotations

import argparse
import csv
import json
import re
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REPORTS_DIR = WORKSPACE_ROOT / "multidisciplinary2.runs"
DEFAULT_DATASET_DIR = WORKSPACE_ROOT / "ml" / "dataset"

REPORT_PATTERNS: tuple[tuple[str, str, str], ...] = (
    ("utilization_synth", "utilization", "synthesis"),
    ("utilization_placed", "utilization", "placed"),
    ("timing_summary_routed", "timing_summary", "routed"),
    ("timing_summary_synth", "timing_summary", "synthesis"),
    ("power_routed", "power", "routed"),
    ("power_synth", "power", "synthesis"),
    ("methodology_drc_routed", "methodology_drc", "routed"),
    ("drc_routed", "drc", "routed"),
    ("drc_opted", "drc", "optimized"),
    ("control_sets_placed", "control_sets", "placed"),
    ("clock_utilization_routed", "clock_utilization", "routed"),
    ("bus_skew_routed", "bus_skew", "routed"),
    ("io_placed", "io", "placed"),
    ("route_status", "route_status", "routed"),
)

RESOURCE_PATTERNS = {
    "lut": re.compile(r"^\s*Slice LUTs?\*?\s*$", re.IGNORECASE),
    "registers": re.compile(r"^\s*Slice Registers?\s*$", re.IGNORECASE),
    "dsp": re.compile(r"^\s*DSPs?\s*$", re.IGNORECASE),
    "bram": re.compile(r"^\s*Block RAM Tile\s*$", re.IGNORECASE),
}

ADDER_SOURCE_PATTERN = re.compile(
    r"/adders/(?:\d+/)?(cia|cla|csa|cska|csla|csum|hca|ksa|ppa|rca)(\d*)\.sv$",
    re.IGNORECASE,
)
ARCHITECTURE_ALIASES = {
    "array_multiplier": "Array",
    "braun_multiplier": "Braun",
}
DATASET_FIELDS = [
    "run_id",
    "design_name",
    "architecture",
    "adder_type",
    "bit_width",
    "device",
    "vivado_version",
    "implementation_stage",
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
    "power_confidence",
    "source_files",
    "parse_status",
    "notes",
]


def classify_report(path: Path, text: str | None = None) -> tuple[str, str] | None:
    name = path.name.lower()
    for suffix, report_type, stage in REPORT_PATTERNS:
        if name.endswith(f"_{suffix}.rpt"):
            return report_type, stage
    if text:
        lower_text = text.lower()
        if "power report" in lower_text:
            return "power", "routed" if "routed" in lower_text else "unknown"
        if "timing summary report" in lower_text:
            return "timing_summary", "routed" if "routed" in lower_text else "unknown"
        if "utilization design information" in lower_text:
            if "fully placed" in lower_text:
                return "utilization", "placed"
            if "synthesized" in lower_text or "synthesised" in lower_text:
                return "utilization", "synthesis"
            return "utilization", "unknown"
    return None


def discover_reports(reports_dir: Path) -> list[Path]:
    root = reports_dir.resolve()
    return sorted(
        path
        for path in root.rglob("*.rpt")
        if path.is_file()
        and not path.is_symlink()
        and path.resolve().is_relative_to(root)
    )


def _parse_number(value: str) -> float | None:
    normalized = value.strip().replace(",", "")
    if not normalized or normalized.upper() in {"NA", "N/A", "---", "*"}:
        return None
    match = re.search(r"(?<![A-Za-z])[-+]?\d+(?:\.\d+)?(?:[Ee][-+]?\d+)?", normalized)
    if not match:
        return None
    try:
        return float(match.group(0))
    except ValueError:
        return None


def _header_value(text: str, label: str) -> str | None:
    match = re.search(rf"^\s*\|\s*{re.escape(label)}\s*:\s*(.*?)\s*\|?\s*$", text, re.MULTILINE | re.IGNORECASE)
    return match.group(1).strip() if match and match.group(1).strip() else None


def _split_table_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _parse_utilization(text: str) -> dict[str, dict[str, Any] | None]:
    metrics: dict[str, dict[str, Any] | None] = {key: None for key in RESOURCE_PATTERNS}
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if not line.lstrip().startswith("|"):
            continue
        headers = _split_table_row(line)
        normalized_headers = [header.lower().replace(" ", "") for header in headers]
        if not any("sitetype" in header for header in normalized_headers):
            continue
        used_index = next((i for i, header in enumerate(normalized_headers) if header == "used"), None)
        available_index = next((i for i, header in enumerate(normalized_headers) if header == "available"), None)
        utilization_index = next((i for i, header in enumerate(normalized_headers) if header.startswith("util")), None)
        if used_index is None:
            continue

        for row in lines[index + 1 :]:
            if row.lstrip().startswith("+") and re.fullmatch(r"[+\-|=\s]+", row):
                continue
            if not row.lstrip().startswith("|"):
                if row.strip():
                    break
                continue
            cells = _split_table_row(row)
            if not cells or re.fullmatch(r"[-+=\s]+", "".join(cells)):
                continue
            label = cells[0]
            metric_key = next(
                (key for key, pattern in RESOURCE_PATTERNS.items() if pattern.fullmatch(label)),
                None,
            )
            if metric_key is None:
                continue
            used = cells[used_index] if used_index < len(cells) else ""
            available = (
                cells[available_index]
                if available_index is not None and available_index < len(cells)
                else None
            )
            utilization = (
                cells[utilization_index]
                if utilization_index is not None and utilization_index < len(cells)
                else None
            )
            metrics[metric_key] = {
                "used": _parse_number(used),
                "available": _parse_number(available or ""),
                "utilization_raw": utilization or None,
            }
    return metrics


def _parse_timing(text: str) -> dict[str, float | None]:
    result = {"wns_ns": None, "tns_ns": None, "data_path_delay_ns": None}
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if "WNS(ns)" not in line or "TNS(ns)" not in line:
            continue
        if line.lstrip().startswith("|"):
            headers = _split_table_row(line)
            header_indexes = {
                "wns_ns": next((i for i, header in enumerate(headers) if "wns(ns)" in header.lower()), -1),
                "tns_ns": next((i for i, header in enumerate(headers) if "tns(ns)" in header.lower()), -1),
            }
        else:
            header_indexes = {"wns_ns": 0, "tns_ns": 1}
        for row in lines[index + 1 :]:
            if not row.strip() or re.fullmatch(r"[\s\-]+", row):
                continue
            if row.lstrip().startswith("|"):
                cells = _split_table_row(row)
                if len(cells) <= max(header_indexes.values(), default=-1):
                    continue
            else:
                cells = re.split(r"\s{2,}", row.strip())
                if len(cells) < 2:
                    continue
                if not re.fullmatch(r"(?:NA|N/A|[-+]?\d+(?:\.\d+)?)", cells[0], re.IGNORECASE):
                    break
                if not re.fullmatch(r"(?:NA|N/A|[-+]?\d+(?:\.\d+)?)", cells[1], re.IGNORECASE):
                    continue
            if "----" in "".join(cells):
                continue
            for key, column in header_indexes.items():
                if column >= 0:
                    result[key] = _parse_number(cells[column])
            break
    if re.search(r"\bData Path Delay\b", text, re.IGNORECASE):
        for line in lines:
            if re.search(r"\bData Path Delay\b", line, re.IGNORECASE):
                result["data_path_delay_ns"] = _parse_number(line.split(":", 1)[-1])
                break
    return result


def _table_power_value(text: str, label_pattern: re.Pattern[str]) -> tuple[float | None, str | None]:
    for line in text.splitlines():
        if not line.lstrip().startswith("|"):
            continue
        cells = _split_table_row(line)
        if len(cells) < 2 or not label_pattern.fullmatch(cells[0]):
            continue
        value = _parse_number(cells[1])
        unit_match = re.search(r"\((mW|W)\)", line, re.IGNORECASE)
        unit = unit_match.group(1).lower() if unit_match else None
        if value is not None and unit == "mw":
            value /= 1000
        return value, unit
    return None, None


def _parse_power(text: str) -> tuple[dict[str, float | None], str | None, list[str]]:
    patterns = {
        "total_power_w": re.compile(r"Total On-Chip Power(?:\s*\((?:mW|W)\))?", re.IGNORECASE),
        "dynamic_power_w": re.compile(r"Dynamic(?:\s*\((?:mW|W)\))?", re.IGNORECASE),
        "static_power_w": re.compile(r"Device Static(?:\s*\((?:mW|W)\))?", re.IGNORECASE),
    }
    values: dict[str, float | None] = {}
    units: dict[str, str | None] = {}
    for key, pattern in patterns.items():
        values[key], units[key] = _table_power_value(text, pattern)

    confidence_match = re.search(
        r"^\s*\|\s*Overall confidence level\s*\|\s*(High|Medium|Low)\s*\|",
        text,
        re.MULTILINE | re.IGNORECASE,
    )
    if not confidence_match:
        confidence_match = re.search(
            r"^\s*\|\s*Confidence Level\s*\|\s*(High|Medium|Low)\s*\|",
            text,
            re.MULTILINE | re.IGNORECASE,
        )
    confidence = confidence_match.group(1).title() if confidence_match else None
    warnings: list[str] = []
    if confidence in {"Low", "Medium"}:
        warnings.append(f"Vivado power confidence is {confidence.lower()}.")

    junction = re.search(r"Junction Temperature\s*\(C\)\s*\|\s*([-+]?\d+(?:\.\d+)?)", text, re.IGNORECASE)
    maximum = re.search(r"Max Ambient\s*\(C\)\s*\|\s*([-+]?\d+(?:\.\d+)?)", text, re.IGNORECASE)
    if junction and maximum and float(junction.group(1)) > float(maximum.group(1)):
        warnings.append("Reported junction temperature exceeds the report's maximum ambient temperature.")
    if "temperature exceeds" in text.lower() or "temperature limit" in text.lower():
        warnings.append("Report contains a temperature-limit warning; power values need review.")
    if values["total_power_w"] is not None and not units["total_power_w"]:
        warnings.append("Total power unit was not identified; the value is retained without unit conversion.")
    return values, confidence, warnings


def parse_report(path: Path, reports_dir: Path) -> dict[str, Any]:
    relative_path = path.relative_to(reports_dir).as_posix()
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as error:
        text = ""
        read_error = error
    else:
        read_error = None
    classification = classify_report(path, text)
    result = parse_report_text(path.name, text, relative_path, classification)
    if read_error:
        result["parse_status"] = "error"
        result["warnings"].append(f"Unable to read report: {read_error.__class__.__name__}.")
    return result


def parse_report_text(
    file_name: str,
    text: str,
    source_path: str | None = None,
    classification: tuple[str, str] | None = None,
) -> dict[str, Any]:
    classification = classification or classify_report(Path(file_name), text)
    result: dict[str, Any] = {
        "source_path": source_path or file_name,
        "report_name": file_name,
        "report_type": classification[0] if classification else "unclassified",
        "implementation_stage": classification[1] if classification else None,
        "design_name": None,
        "architecture": None,
        "adder_type": None,
        "bit_width": None,
        "device": None,
        "vivado_version": None,
        "resources": {key: None for key in RESOURCE_PATTERNS},
        "timing": {"wns_ns": None, "tns_ns": None, "data_path_delay_ns": None},
        "power": {"total_power_w": None, "dynamic_power_w": None, "static_power_w": None},
        "power_confidence": None,
        "warnings": [],
        "parse_status": "unclassified" if classification is None else "parsed",
        "expected_output": None,
    }
    result["design_name"] = _header_value(text, "Design")
    result["device"] = _header_value(text, "Device")
    tool_version = _header_value(text, "Tool Version")
    if tool_version:
        match = re.search(r"Vivado\s+v?\.?([\w.]+)", tool_version, re.IGNORECASE)
        result["vivado_version"] = match.group(1) if match else tool_version
    if classification:
        report_type = classification[0]
        if report_type == "utilization":
            result["resources"] = _parse_utilization(text)
        elif report_type == "timing_summary":
            result["timing"] = _parse_timing(text)
            if re.search(r"There are no user specified timing constraints", text, re.IGNORECASE):
                result["warnings"].append("No user-specified timing constraints; WNS/TNS are not available.")
        elif report_type == "power":
            result["power"], result["power_confidence"], power_warnings = _parse_power(text)
            result["warnings"].extend(power_warnings)
    if not result["design_name"]:
        result["warnings"].append("Report does not identify a design name.")
        result["parse_status"] = "needs_review"
    has_metrics = (
        any(value is not None for value in result["resources"].values())
        or any(value is not None for value in result["timing"].values())
        or any(value is not None for value in result["power"].values())
    )
    if (
        classification
        and classification[0] in {"utilization", "timing_summary", "power"}
        and not has_metrics
        and not re.search(
            r"Vivado\s+Design\s+Suite|Utilization\s+Design\s+Information|Timing\s+Summary\s+Report|Power\s+Report",
            text,
            re.IGNORECASE,
        )
    ):
        result["warnings"].append("Unable to identify the expected Vivado report structure.")
        result["parse_status"] = "needs_review"
    return result


def _run_metadata(stage_dir: Path) -> dict[str, Any]:
    metadata: dict[str, Any] = {
        "expected_outputs": set(),
        "top_module": None,
        "architecture": None,
        "adder_type": None,
        "bit_width": None,
        "device": None,
        "warnings": [],
    }
    gen_run = stage_dir / "gen_run.xml"
    if not gen_run.is_file() or gen_run.is_symlink():
        metadata["warnings"].append("Vivado gen_run.xml metadata is unavailable.")
        return metadata

    try:
        root = ET.parse(gen_run).getroot()
    except (ET.ParseError, OSError):
        metadata["warnings"].append("Vivado gen_run.xml metadata could not be parsed.")
        return metadata

    metadata["expected_outputs"] = {
        item.get("Name")
        for item in root.findall("./File")
        if item.get("Name")
    }
    metadata["device"] = root.get("LaunchPart")
    sources = root.find("./FileSet[@Name='sources']")
    if sources is None:
        metadata["warnings"].append("Source configuration is missing from gen_run.xml.")
        return metadata

    top_modules = {
        option.get("Val")
        for option in sources.findall(".//Option[@Name='TopModule']")
        if option.get("Val")
    }
    if len(top_modules) == 1:
        metadata["top_module"] = next(iter(top_modules))
        metadata["architecture"] = ARCHITECTURE_ALIASES.get(metadata["top_module"].lower())
    elif top_modules:
        metadata["warnings"].append("Multiple top-module values found in run metadata.")

    adder_codes: set[str] = set()
    widths: set[int] = set()
    for source in sources.findall(".//File"):
        file_info = source.find("FileInfo")
        disabled = file_info is not None and any(
            attribute.get("Name") == "AutoDisabled" and attribute.get("Val") == "1"
            for attribute in file_info.findall("Attr")
        )
        if disabled:
            continue
        source_path = source.get("Path", "").replace("\\", "/")
        match = ADDER_SOURCE_PATTERN.search(source_path)
        if not match:
            continue
        adder_codes.add(match.group(1).upper())
        if match.group(2):
            widths.add(int(match.group(2)))
        else:
            parent_width = re.search(r"/adders/(\d+)/", source_path)
            if parent_width:
                widths.add(int(parent_width.group(1)))

    if len(adder_codes) == 1:
        metadata["adder_type"] = next(iter(adder_codes))
    elif len(adder_codes) > 1:
        metadata["warnings"].append("Adder type is ambiguous in active source metadata.")
    if len(widths) == 1:
        metadata["bit_width"] = next(iter(widths))
    elif len(widths) > 1:
        metadata["warnings"].append("Bit width is ambiguous in active source metadata.")
    if not adder_codes:
        metadata["warnings"].append("Active adder source was not identified.")
    if not widths:
        metadata["warnings"].append("Bit width was not identified from active source files.")
    return metadata


def _stage_directories(run_dir: Path) -> dict[str, Path]:
    return {
        "synthesis": run_dir / "synth_1",
        "placed": run_dir / "impl_1",
        "routed": run_dir / "impl_1",
    }


def _dataset_row(run_id: str, design_name: str, reports: list[dict[str, Any]], reports_dir: Path) -> dict[str, Any]:
    run_dir = reports_dir / run_id
    metadata_by_stage = {
        stage: _run_metadata(stage_dir)
        for stage, stage_dir in _stage_directories(run_dir).items()
        if stage_dir.exists()
    }
    warnings: list[str] = []
    for item in reports:
        warnings.extend(item["warnings"])
        if item["expected_output"] is False:
            warnings.append(f"{item['source_path']} is not listed as an output in its gen_run.xml; excluded from consolidation.")
    eligible = [item for item in reports if item["expected_output"] is not False and item["parse_status"] == "parsed"]

    by_type: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in eligible:
        if item["report_type"] in {"utilization", "timing_summary", "power"}:
            by_type[f"{item['report_type']}:{item['implementation_stage']}"].append(item)

    unique_by_type: dict[str, dict[str, Any]] = {}
    for report_type, items in by_type.items():
        if len(items) == 1:
            unique_by_type[report_type] = items[0]
        else:
            warnings.append(f"Multiple matching reports for {report_type}; those values were not selected.")

    config_metadata = next(
        (
            metadata
            for metadata in metadata_by_stage.values()
            if metadata.get("top_module") == design_name
        ),
        None,
    )
    if config_metadata is None:
        warnings.append("No run metadata confirms this report design; row requires review.")
    else:
        warnings.extend(config_metadata["warnings"])

    def get_report(key: str) -> dict[str, Any] | None:
        return unique_by_type.get(key)

    synth_util = get_report("utilization:synthesis")
    placed_util = get_report("utilization:placed")
    routed_timing = get_report("timing_summary:routed")
    routed_power = get_report("power:routed")
    if synth_util is None:
        warnings.append("Expected synthesis utilization report is missing.")
    if placed_util is None:
        warnings.append("Placed utilization report is missing.")
    if routed_timing is None:
        warnings.append("Routed timing summary is missing.")
    if routed_power is None:
        warnings.append("Routed power report is missing.")

    def resource_value(report: dict[str, Any] | None, resource: str) -> float | None:
        metric = report["resources"][resource] if report else None
        return metric["used"] if metric else None

    def timing_value(key: str) -> float | None:
        return routed_timing["timing"][key] if routed_timing else None

    def power_value(key: str) -> float | None:
        return routed_power["power"][key] if routed_power else None

    devices = {item["device"] for item in reports if item["device"]}
    versions = {item["vivado_version"] for item in reports if item["vivado_version"]}
    if len(versions) > 1:
        warnings.append("Vivado version values conflict within this run/design group.")

    architecture = config_metadata["architecture"] if config_metadata else None
    if config_metadata and config_metadata["device"]:
        device = config_metadata["device"]
        expected_device = re.sub(r"[^a-z0-9]", "", device.lower()).removeprefix("xc")
        for reported_device in devices:
            normalized_reported = re.sub(
                r"[^a-z0-9]", "", reported_device.lower()
            ).removeprefix("xc")
            if not (
                expected_device.startswith(normalized_reported)
                or normalized_reported.startswith(expected_device)
            ):
                warnings.append("Report device does not match the Vivado run metadata.")
                device = None
                break
    else:
        device = next(iter(devices)) if len(devices) == 1 else None
        if len(devices) > 1:
            warnings.append("Report device values conflict within this run/design group.")
    if config_metadata and config_metadata["top_module"] != design_name:
        warnings.append("Report design does not match the run metadata top module.")
        architecture = None

    source_records = [
        item
        for item in eligible
        if item["report_type"] in {"utilization", "timing_summary", "power"}
    ]
    sources = [item["source_path"] for item in source_records]
    source_stages = {item["implementation_stage"] for item in source_records}
    power_confidence = routed_power["power_confidence"] if routed_power else None
    if power_confidence in {"Low", "Medium"}:
        warnings.append(f"Power target excluded from training: report confidence is {power_confidence.lower()}.")
    parse_status = "ok" if not warnings else "needs_review"

    return {
        "run_id": run_id,
        "design_name": design_name,
        "architecture": architecture,
        "adder_type": config_metadata["adder_type"] if config_metadata else None,
        "bit_width": config_metadata["bit_width"] if config_metadata else None,
        "device": device,
        "vivado_version": next(iter(versions)) if len(versions) == 1 else None,
        "implementation_stage": ",".join(sorted(source_stages)),
        "lut_synth": resource_value(synth_util, "lut"),
        "lut_placed": resource_value(placed_util, "lut"),
        "registers_placed": resource_value(placed_util, "registers"),
        "dsp_placed": resource_value(placed_util, "dsp"),
        "bram_placed": resource_value(placed_util, "bram"),
        "timing_wns_ns": timing_value("wns_ns"),
        "timing_tns_ns": timing_value("tns_ns"),
        "data_path_delay_ns": timing_value("data_path_delay_ns"),
        "total_power_w": power_value("total_power_w"),
        "dynamic_power_w": power_value("dynamic_power_w"),
        "static_power_w": power_value("static_power_w"),
        "power_confidence": power_confidence,
        "source_files": json.dumps(sources, separators=(",", ":")),
        "parse_status": parse_status,
        "notes": " ".join(dict.fromkeys(warnings)),
    }


def _write_csv_atomic(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", newline="", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temporary_path = Path(handle.name)
        writer = csv.DictWriter(handle, fieldnames=DATASET_FIELDS)
        writer.writeheader()
        writer.writerows(records)
    temporary_path.replace(path)


def build_dataset(reports_dir: Path, output_dir: Path) -> dict[str, Any]:
    reports_dir = reports_dir.resolve()
    if not reports_dir.is_dir():
        raise FileNotFoundError(f"Vivado report directory not found: {reports_dir}")

    report_paths = discover_reports(reports_dir)
    if not report_paths:
        raise ValueError(f"No .rpt files found under: {reports_dir}")

    audits = [parse_report(path, reports_dir) for path in report_paths]
    for item, path in zip(audits, report_paths):
        run_id = path.parent.parent.relative_to(reports_dir).as_posix()
        stage_metadata = _run_metadata(path.parent)
        expected_outputs = stage_metadata["expected_outputs"]
        item["expected_output"] = path.name in expected_outputs if expected_outputs else None
        if item["expected_output"] is False:
            item["warnings"].append("Report filename is not declared by the adjacent gen_run.xml.")
            item["parse_status"] = "needs_review"
        for key in ("architecture", "adder_type", "bit_width"):
            item[key] = stage_metadata.get(key)
        if item["design_name"] and stage_metadata.get("top_module"):
            if item["design_name"] != stage_metadata["top_module"]:
                item["warnings"].append("Report design differs from the adjacent run metadata top module.")
        item["run_id"] = run_id
        item["run_metadata_warnings"] = stage_metadata["warnings"]

    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for item in audits:
        if (
            item["expected_output"] is True
            and item["parse_status"] == "parsed"
            and item["design_name"]
            and item["report_type"] != "unclassified"
        ):
            groups[(item["run_id"], item["design_name"])].append(item)

    dataset = [
        _dataset_row(run_id, design_name, records, reports_dir)
        for (run_id, design_name), records in sorted(groups.items())
    ]
    output_dir.mkdir(parents=True, exist_ok=True)
    dataset_path = output_dir / "vlsi_metrics.csv"
    audit_path = output_dir / "report_audit.jsonl"
    summary_path = output_dir / "parse_summary.json"
    _write_csv_atomic(dataset_path, dataset)
    audit_path.write_text(
        "".join(json.dumps(item, sort_keys=True) + "\n" for item in audits),
        encoding="utf-8",
    )

    by_type = Counter(item["report_type"] for item in audits)
    statuses = Counter(item["parse_status"] for item in audits)
    stages = Counter(
        item["implementation_stage"] or "unclassified"
        for item in audits
    )
    summary = {
        "reports_dir": str(reports_dir),
        "discovered_report_count": len(report_paths),
        "report_type_counts": dict(sorted(by_type.items())),
        "stage_counts": dict(sorted(stages.items())),
        "parse_status_counts": dict(sorted(statuses.items())),
        "expected_output_count": sum(item["expected_output"] is True for item in audits),
        "unmatched_report_count": sum(item["expected_output"] is False for item in audits),
        "consolidated_record_count": len(dataset),
        "review_record_count": sum(row["parse_status"] != "ok" for row in dataset),
        "dataset_csv": str(dataset_path),
        "audit_jsonl": str(audit_path),
        "limitations": [
            "Rows are consolidated only by exact run-folder and Vivado design-name matches.",
            "Files not declared by adjacent gen_run.xml metadata are retained in the audit but excluded from consolidated rows.",
            "Timing targets remain empty when timing reports do not provide constrained WNS/TNS or a labeled data-path delay.",
            "Low- or medium-confidence power values are retained for provenance but excluded from model training.",
        ],
    }
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports-dir", type=Path, default=DEFAULT_REPORTS_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_DATASET_DIR)
    args = parser.parse_args()
    summary = build_dataset(args.reports_dir, args.output_dir)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
