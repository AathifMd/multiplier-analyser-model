from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from ml.scripts.parse_reports import DATASET_FIELDS, _parse_utilization, parse_report_text
from ml.scripts.prepare_lut_dataset import prepare_lut_dataset
from ml.scripts.validate_dataset import validate_dataset


class ReportParsingTests(unittest.TestCase):
    def test_utilization_table_reads_values_after_border(self) -> None:
        text = """| Site Type | Used | Fixed | Available | Util% |
+------------+------+-------+-----------+-------+
| Slice LUTs | 12   | 0     | 100       | 12.00 |
| Block RAM Tile | 1 | 0 | 20 | 5.00 |
+------------+------+-------+-----------+-------+
"""
        metrics = _parse_utilization(text)
        self.assertEqual(metrics["lut"]["used"], 12)
        self.assertEqual(metrics["lut"]["utilization_raw"], "12.00")
        self.assertEqual(metrics["bram"]["used"], 1)

    def test_upload_parser_does_not_infer_missing_metrics(self) -> None:
        text = """| Design : array_multiplier |
| Device : xc7a50tcpg236-1 |
| Tool Version : Vivado v.2018.3 (64-bit) |
| Site Type | Used | Fixed | Available | Util% |
+------------+------+-------+-----------+-------+
| Slice LUTs | 12 | 0 | 100 | 12.00 |
"""
        parsed = parse_report_text(
            "array_multiplier_utilization_placed.rpt",
            text,
            classification=("utilization", "placed"),
        )
        self.assertEqual(parsed["resources"]["lut"]["used"], 12)
        self.assertEqual(parsed["timing"]["data_path_delay_ns"], None)
        self.assertEqual(parsed["power"]["total_power_w"], None)
        self.assertEqual(parsed["vivado_version"], "2018.3")

    def test_unrecognized_report_is_needs_review(self) -> None:
        parsed = parse_report_text("unknown.rpt", "not a Vivado report")
        self.assertEqual(parsed["parse_status"], "needs_review")


class DatasetValidationTests(unittest.TestCase):
    @staticmethod
    def _write_valid_lut_report(report_path: Path) -> None:
        report_path.parent.mkdir(parents=True)
        report_path.write_text(
            """| Tool Version : Vivado v.2018.3 (64-bit) |
| Design       : array_multiplier |
| Device       : xc7a50tcpg236-1 |

Utilization Design Information
| Site Type | Used | Fixed | Available | Util% |
+------------+------+-------+-----------+-------+
| Slice LUTs | 12 | 0 | 100 | 12.00 |
+------------+------+-------+-----------+-------+
""",
            encoding="utf-8",
        )
        (report_path.parent / "gen_run.xml").write_text(
            """<GenRun LaunchPart="xc7a50tcpg236-1">
  <File Name="array_multiplier_utilization_placed.rpt"/>
  <FileSet Name="sources">
    <Option Name="TopModule" Val="array_multiplier"/>
    <File Path="$PSRCDIR/sources_1/new/adders/cia4.sv"/>
  </FileSet>
</GenRun>
""",
            encoding="utf-8",
        )

    def _write_record(
        self,
        dataset_path: Path,
        report_relative_path: str,
        power_confidence: str,
        lut_value: int = 12,
    ) -> None:
        record = {field: "" for field in DATASET_FIELDS}
        record.update(
            {
                "run_id": "am_cia_2",
                "design_name": "array_multiplier",
                "architecture": "Array",
                "adder_type": "CIA",
                "bit_width": 4,
                "device": "xc7a50tcpg236-1",
                "implementation_stage": "placed",
                "lut_placed": lut_value,
                "total_power_w": 1.0,
                "power_confidence": power_confidence,
                "source_files": json.dumps([report_relative_path]),
                "parse_status": "needs_review",
                "notes": "Low confidence; no timing constraints.",
            }
        )
        with dataset_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=DATASET_FIELDS)
            writer.writeheader()
            writer.writerow(record)

    def test_low_confidence_power_is_not_model_eligible(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            reports = root / "reports"
            report_path = reports / "am_cia_2" / "impl_1" / "array_multiplier_utilization_placed.rpt"
            self._write_valid_lut_report(report_path)
            dataset_path = root / "vlsi_metrics.csv"
            self._write_record(dataset_path, report_path.relative_to(reports).as_posix(), "Low")

            summary = validate_dataset(dataset_path, reports)

            self.assertTrue(summary["validation_passed"])
            self.assertEqual(summary["target_eligibility"]["lut_placed"]["eligible_count"], 1)
            self.assertEqual(summary["lut_source_verification"]["verified_count"], 1)
            self.assertEqual(summary["target_eligibility"]["total_power_w"]["eligible_count"], 0)
            self.assertEqual(
                summary["target_eligibility"]["total_power_w"]["ineligible_reasons"],
                {"power report confidence is not high": 1},
            )

    def test_lut_label_must_match_source_report(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            reports = root / "reports"
            report_path = reports / "am_cia_2" / "impl_1" / "array_multiplier_utilization_placed.rpt"
            self._write_valid_lut_report(report_path)
            dataset_path = root / "vlsi_metrics.csv"
            self._write_record(
                dataset_path,
                report_path.relative_to(reports).as_posix(),
                "Low",
                lut_value=13,
            )

            summary = validate_dataset(dataset_path, reports)

            self.assertEqual(summary["lut_source_verification"]["unverified_count"], 1)
            self.assertEqual(
                summary["lut_source_verification"]["records"][0]["reason"],
                "dataset placed LUT value does not match the source report",
            )
            self.assertEqual(summary["target_eligibility"]["lut_placed"]["eligible_count"], 0)

    def test_lut_report_must_belong_to_the_dataset_run(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            reports = root / "reports"
            expected_report = (
                reports
                / "am_cia_2"
                / "impl_1"
                / "array_multiplier_utilization_placed.rpt"
            )
            other_run_report = (
                reports
                / "other_run"
                / "impl_1"
                / "array_multiplier_utilization_placed.rpt"
            )
            self._write_valid_lut_report(expected_report)
            self._write_valid_lut_report(other_run_report)
            dataset_path = root / "vlsi_metrics.csv"
            self._write_record(
                dataset_path,
                other_run_report.relative_to(reports).as_posix(),
                "Low",
            )

            summary = validate_dataset(dataset_path, reports)

            self.assertEqual(summary["target_eligibility"]["lut_placed"]["eligible_count"], 0)
            self.assertEqual(
                summary["lut_source_verification"]["records"][0]["reason"],
                "placed utilization report association is missing or ambiguous",
            )

    def test_lut_preparation_writes_a_separate_filtered_dataset(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            reports = root / "reports"
            report_path = reports / "am_cia_2" / "impl_1" / "array_multiplier_utilization_placed.rpt"
            self._write_valid_lut_report(report_path)
            source_dataset = root / "vlsi_metrics.csv"
            self._write_record(
                source_dataset,
                report_path.relative_to(reports).as_posix(),
                "Low",
            )
            output_dataset = root / "lut_verified" / "vlsi_metrics.csv"

            audit = prepare_lut_dataset(source_dataset, reports, output_dataset)

            with source_dataset.open(newline="", encoding="utf-8") as handle:
                source_rows = list(csv.DictReader(handle))
            with output_dataset.open(newline="", encoding="utf-8") as handle:
                output_rows = list(csv.DictReader(handle))
            self.assertEqual(len(source_rows), 1)
            self.assertEqual(len(output_rows), 1)
            self.assertEqual(audit["verified_training_record_count"], 1)
            self.assertTrue((output_dataset.parent / "lut_dataset_audit.json").is_file())


if __name__ == "__main__":
    unittest.main()
